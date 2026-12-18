import json

from ..core.redis import get_redis

_CONVERSATION_PREFIX = "conversation:"
_USER_INDEX_PREFIX = "user_conversations:"


def _conversation_key(conversation_id: str) -> str:
    return f"{_CONVERSATION_PREFIX}{conversation_id}"


def _user_index_key(user_id: int) -> str:
    return f"{_USER_INDEX_PREFIX}{user_id}"


def _dump(conversation: dict) -> str:
    return json.dumps(conversation, ensure_ascii=False)


async def create_conversation(conversation: dict, ttl_seconds: int) -> None:
    redis = get_redis()
    user_index_key = _user_index_key(conversation["user_id"])
    pipe = redis.pipeline()
    pipe.set(
        _conversation_key(conversation["id"]),
        _dump(conversation),
        ex=ttl_seconds,
    )
    pipe.sadd(user_index_key, conversation["id"])
    pipe.expire(user_index_key, ttl_seconds)
    await pipe.execute()


async def get_conversation(
    user_id: int,
    conversation_id: str,
) -> dict | None:
    raw = await get_redis().get(_conversation_key(conversation_id))
    if raw is None:
        return None
    try:
        conversation = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if conversation.get("user_id") != user_id:
        return None
    return conversation


async def save_conversation(conversation: dict, ttl_seconds: int) -> None:
    redis = get_redis()
    pipe = redis.pipeline()
    pipe.set(
        _conversation_key(conversation["id"]),
        _dump(conversation),
        ex=ttl_seconds,
    )
    pipe.expire(_user_index_key(conversation["user_id"]), ttl_seconds)
    await pipe.execute()


async def delete_conversation(user_id: int, conversation_id: str) -> bool:
    if await get_conversation(user_id, conversation_id) is None:
        return False
    redis = get_redis()
    pipe = redis.pipeline()
    pipe.delete(_conversation_key(conversation_id))
    pipe.srem(_user_index_key(user_id), conversation_id)
    await pipe.execute()
    return True


async def list_conversations(user_id: int) -> list[dict]:
    redis = get_redis()
    index_key = _user_index_key(user_id)
    conversation_ids = await redis.smembers(index_key)
    if not conversation_ids:
        return []

    keys = [_conversation_key(conversation_id) for conversation_id in conversation_ids]
    raw_values = await redis.mget(keys)
    conversations: list[dict] = []
    stale_ids: list[str] = []
    for conversation_id, raw in zip(conversation_ids, raw_values):
        if raw is None:
            stale_ids.append(conversation_id)
            continue
        try:
            conversation = json.loads(raw)
        except json.JSONDecodeError:
            stale_ids.append(conversation_id)
            continue
        if conversation.get("user_id") == user_id:
            conversations.append(conversation)

    if stale_ids:
        await redis.srem(index_key, *stale_ids)

    conversations.sort(key=lambda item: item.get("updated_at", ""), reverse=True)
    return conversations
