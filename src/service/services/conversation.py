import json
import logging
import uuid
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, Field, ValidationError
from redis.exceptions import RedisError
from starlette import status

from ..core import config, llm, scenarios
from ..core.llm import LlmError
from ..repositories import conversation as conversation_repository
from ..schemas import (
    ChatReplyResponse,
    ConversationCreateRequest,
    ConversationCreatedResponse,
    ConversationDetailResponse,
    ConversationInfo,
    ConversationListResponse,
    ConversationMessageCreateRequest,
    ConversationMessageOut,
    ScenarioListResponse,
    ScenarioOut,
    TaskStatusOut,
)
from .errors import ServiceError

logger = logging.getLogger(__name__)

_TASK_JUDGE_TEMPERATURE = 0.1
_TASK_JUDGE_MAX_TOKENS = 512
_COMPLETION_HINT = "任务已完成！你可以继续用英语练习，或结束本次对话。"
_TASK_NOT_COMPLETED_HINT = "可以先阅读场景背景和任务要求，然后开始对话。"


class _TaskEvaluation(BaseModel):
    completed: bool = Field(default=False)
    progress: str = Field(default="")
    missing: list[str] = Field(default_factory=list)
    hint: str = Field(default="")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ttl_hours() -> float:
    return max(config.CONVERSATION_TTL_HOURS, 0.001)


def _ttl_seconds() -> int:
    return max(1, int(_ttl_hours() * 3600))


async def _redis_call(awaitable):
    try:
        return await awaitable
    except RedisError as exc:
        logger.exception("Redis conversation store request failed")
        raise ServiceError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "会话存储服务不可用",
        ) from exc


def _scenario_out(scenario: dict) -> ScenarioOut:
    return ScenarioOut.model_validate(scenario)


def _task_out(
    task: dict,
    *,
    just_completed: bool = False,
) -> TaskStatusOut:
    return TaskStatusOut(
        completed=bool(task.get("completed", False)),
        just_completed=just_completed,
        progress=task.get("progress", ""),
        missing=list(task.get("missing", [])),
        hint=task.get("hint", ""),
    )


def _message_out(message: dict) -> ConversationMessageOut:
    return ConversationMessageOut(
        role=message["role"],
        content=message["content"],
        created_at=message["created_at"],
    )


def _scenario_for(conversation: dict) -> dict:
    scenario = scenarios.get_scenario(conversation["scenario_id"])
    if scenario is None:
        raise ServiceError(status.HTTP_404_NOT_FOUND, "场景不存在")
    return scenario


def _context_messages(conversation: dict) -> list[dict]:
    messages = conversation.get("messages", [])
    if config.LLM_CHAT_MAX_CONTEXT_MESSAGES > 0:
        return messages[-config.LLM_CHAT_MAX_CONTEXT_MESSAGES:]
    return list(messages)


def _roleplay_system_prompt(scenario: dict) -> str:
    requirements = "\n".join(f"- {item}" for item in scenario["requirements"])
    return (
        f"You are acting as {scenario['ai_role']} in a role-play conversation.\n"
        f"Scenario background: {scenario['background']}\n"
        f"The user is {scenario['user_role']}.\n"
        f"The user's task: {scenario['task']}\n"
        f"Task requirements:\n{requirements}\n"
        "Rules:\n"
        "1. Stay in character at all times and respond naturally in English.\n"
        "2. Keep each reply concise (1-3 sentences) and suitable for an English learner.\n"
        "3. Remember and naturally use information from earlier turns so the conversation stays coherent.\n"
        "4. End your reply with a question or prompt that encourages the user to continue speaking.\n"
        "5. Do not complete the task on behalf of the user, explain the rubric, or break character."
    )


def _judge_system_prompt(scenario: dict) -> str:
    requirements = "\n".join(
        f"{index}. {item}"
        for index, item in enumerate(scenario["requirements"], start=1)
    )
    return (
        "You are a strict evaluator judging whether the user has completed the task "
        "in an English role-play conversation. Judge based on the actual information "
        "the user provided in the conversation history, not merely on the user claiming "
        "that the task is done. Only mark completed=true when every requirement below "
        "is clearly satisfied by what the user has said.\n"
        f"Scenario background: {scenario['background']}\n"
        f"AI role: {scenario['ai_role']}\n"
        f"User role: {scenario['user_role']}\n"
        f"Task: {scenario['task']}\n"
        f"Requirements:\n{requirements}\n"
        "Return only a JSON object with exactly these fields:\n"
        '{"completed": false, "progress": "简短中文进度总结", '
        '"missing": ["尚未满足的要求"], '
        '"hint": "给用户的下一步提示；如果已完成则给完成提示"}\n'
        "Use Chinese for progress, missing and hint. Do not output Markdown fences."
    )


def list_scenarios() -> ScenarioListResponse:
    return ScenarioListResponse(
        scenarios=[_scenario_out(scenario) for scenario in scenarios.SCENARIOS]
    )


async def create_conversation(
    user_id: int,
    request: ConversationCreateRequest,
) -> ConversationCreatedResponse:
    scenario = scenarios.get_scenario(request.scenario_id)
    if scenario is None:
        raise ServiceError(status.HTTP_404_NOT_FOUND, "场景不存在")

    now = _now()
    expires_at = now + timedelta(hours=_ttl_hours())
    conversation = {
        "id": f"conv_{uuid.uuid4().hex}",
        "user_id": user_id,
        "scenario_id": scenario["id"],
        "messages": [
            {
                "role": "assistant",
                "content": scenario["opening_message"],
                "created_at": now.isoformat(),
            }
        ],
        "task": {
            "completed": False,
            "progress": "对话尚未开始",
            "missing": list(scenario["requirements"]),
            "hint": _TASK_NOT_COMPLETED_HINT,
        },
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
    }
    await _redis_call(
        conversation_repository.create_conversation(conversation, _ttl_seconds())
    )
    return ConversationCreatedResponse(
        conversation_id=conversation["id"],
        scenario=_scenario_out(scenario),
        messages=[_message_out(message) for message in conversation["messages"]],
        task=_task_out(conversation["task"]),
        expires_at=conversation["expires_at"],
    )


async def _get_owned(user_id: int, conversation_id: str) -> dict:
    conversation = await _redis_call(
        conversation_repository.get_conversation(user_id, conversation_id)
    )
    if conversation is None:
        raise ServiceError(status.HTTP_404_NOT_FOUND, "对话不存在或已过期")
    return conversation


async def get_conversation(
    user_id: int,
    conversation_id: str,
) -> ConversationDetailResponse:
    conversation = await _get_owned(user_id, conversation_id)
    return ConversationDetailResponse(
        conversation_id=conversation["id"],
        scenario=_scenario_out(_scenario_for(conversation)),
        messages=[_message_out(message) for message in conversation["messages"]],
        task=_task_out(conversation["task"]),
        created_at=conversation["created_at"],
        updated_at=conversation["updated_at"],
        expires_at=conversation["expires_at"],
    )


async def list_conversations(user_id: int) -> ConversationListResponse:
    conversations = await _redis_call(
        conversation_repository.list_conversations(user_id)
    )
    items = []
    for conversation in conversations:
        scenario = scenarios.get_scenario(conversation["scenario_id"])
        if scenario is None:
            continue
        items.append(
            ConversationInfo(
                conversation_id=conversation["id"],
                scenario_id=scenario["id"],
                scenario_title=scenario["title"],
                task_completed=bool(
                    conversation.get("task", {}).get("completed", False)
                ),
                message_count=len(conversation.get("messages", [])),
                created_at=conversation["created_at"],
                updated_at=conversation["updated_at"],
                expires_at=conversation["expires_at"],
            )
        )
    return ConversationListResponse(conversations=items)


async def delete_conversation(user_id: int, conversation_id: str) -> None:
    deleted = await _redis_call(
        conversation_repository.delete_conversation(user_id, conversation_id)
    )
    if not deleted:
        raise ServiceError(status.HTTP_404_NOT_FOUND, "对话不存在或已过期")


def _parse_task_evaluation(content: str) -> _TaskEvaluation:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        return _TaskEvaluation.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValidationError):
        logger.exception("Invalid task evaluation payload: %s", text[:500])
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "任务判断结果格式异常",
        )


async def send_message(
    user_id: int,
    conversation_id: str,
    request: ConversationMessageCreateRequest,
) -> ChatReplyResponse:
    content = request.content.strip()
    if not content:
        raise ServiceError(status.HTTP_400_BAD_REQUEST, "content 不能为空")
    if not llm.is_configured():
        raise ServiceError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "大模型服务未配置",
        )

    conversation = await _get_owned(user_id, conversation_id)
    scenario = _scenario_for(conversation)
    history = _context_messages(conversation)
    history_dicts = [
        {"role": message["role"], "content": message["content"]}
        for message in history
    ]

    roleplay_messages = [
        {
            "role": "system",
            "content": _roleplay_system_prompt(scenario),
        },
        *history_dicts,
        {"role": "user", "content": content},
    ]
    try:
        reply_result = await llm.chat_completion(
            roleplay_messages,
            temperature=config.LLM_CHAT_TEMPERATURE,
            max_tokens=config.LLM_CHAT_MAX_TOKENS,
            timeout=config.LLM_CHAT_TIMEOUT_SECONDS,
        )
    except LlmError:
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "大模型服务调用失败",
        )
    reply_content = reply_result.content.strip()
    if not reply_content:
        raise ServiceError(
            status.HTTP_502_BAD_GATEWAY,
            "大模型未返回内容",
        )

    evaluation: _TaskEvaluation | None = None
    if not conversation["task"].get("completed", False):
        transcript_lines = [
            (
                f"{'User' if message['role'] == 'user' else 'Assistant'}: "
                f"{message['content']}"
            )
            for message in [
                *history_dicts,
                {"role": "user", "content": content},
                {"role": "assistant", "content": reply_content},
            ]
        ]
        judge_messages = [
            {
                "role": "system",
                "content": _judge_system_prompt(scenario),
            },
            {
                "role": "user",
                "content": (
                    "Conversation history:\n"
                    + "\n".join(transcript_lines)
                    + "\n\nEvaluate the user's task completion and return the JSON object."
                ),
            },
        ]
        try:
            judge_result = await llm.chat_completion(
                judge_messages,
                response_format={"type": "json_object"},
                temperature=_TASK_JUDGE_TEMPERATURE,
                max_tokens=_TASK_JUDGE_MAX_TOKENS,
                timeout=config.LLM_CHAT_TIMEOUT_SECONDS,
            )
        except LlmError:
            raise ServiceError(
                status.HTTP_502_BAD_GATEWAY,
                "任务判断服务调用失败",
            )
        evaluation = _parse_task_evaluation(judge_result.content)
        if evaluation.completed and not evaluation.hint:
            evaluation.hint = _COMPLETION_HINT
        if evaluation.completed:
            evaluation.missing = []

    now = _now()
    expires_at = now + timedelta(hours=_ttl_hours())
    was_completed = bool(conversation["task"].get("completed", False))
    conversation["messages"].extend(
        [
            {
                "role": "user",
                "content": content,
                "created_at": now.isoformat(),
            },
            {
                "role": "assistant",
                "content": reply_content,
                "created_at": now.isoformat(),
            },
        ]
    )
    task = conversation["task"]
    if evaluation is not None:
        completed = evaluation.completed or was_completed
        task["completed"] = completed
        task["progress"] = evaluation.progress or task.get("progress", "")
        task["missing"] = [] if completed else evaluation.missing
        task["hint"] = evaluation.hint or (
            _COMPLETION_HINT if completed else task.get("hint", _TASK_NOT_COMPLETED_HINT)
        )
    conversation["updated_at"] = now.isoformat()
    conversation["expires_at"] = expires_at.isoformat()
    await _redis_call(
        conversation_repository.save_conversation(conversation, _ttl_seconds())
    )

    return ChatReplyResponse(
        conversation_id=conversation["id"],
        reply=_message_out(conversation["messages"][-1]),
        task=_task_out(
            task,
            just_completed=bool(task.get("completed", False)) and not was_completed,
        ),
        expires_at=conversation["expires_at"],
    )
