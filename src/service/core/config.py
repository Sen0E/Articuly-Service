import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[3] / ".env")

JWT_ALGORITHM = os.environ.get("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.environ.get("REFRESH_TOKEN_EXPIRE_DAYS", "30"))

SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.qq.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "465"))
SMTP_USERNAME = os.environ.get("SMTP_USERNAME", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM_NAME = os.environ.get("SMTP_FROM_NAME", "Service")

VERIFICATION_CODE_TTL_MINUTES = int(os.environ.get("VERIFICATION_CODE_TTL_MINUTES", "10"))
VERIFICATION_CODE_COOLDOWN_SECONDS = int(
    os.environ.get("VERIFICATION_CODE_COOLDOWN_SECONDS", "60")
)

SOE_HOST = os.environ.get("SOE_HOST", "soe.cloud.tencent.com")
SOE_APP_ID = os.environ.get("SOE_APP_ID", "")
SOE_SECRET_ID = os.environ.get("SOE_SECRET_ID", "")
SOE_SECRET_KEY = os.environ.get("SOE_SECRET_KEY", "")
SOE_TIMEOUT_SECONDS = int(os.environ.get("SOE_TIMEOUT_SECONDS", "60"))

LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.siliconflow.cn/v1")
LLM_API_KEY = os.environ.get("LLM_API_KEY") or os.environ.get(
    "SILICONFLOW_API_KEY", ""
)
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-ai/DeepSeek-V3.2")
LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.7"))
LLM_MAX_TOKENS = int(os.environ.get("LLM_MAX_TOKENS", "1024"))
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "60"))
LLM_ENABLE_THINKING = os.environ.get(
    "LLM_ENABLE_THINKING", "false"
).strip().lower() in {"1", "true", "yes", "on"}
LLM_THINKING_BUDGET = int(os.environ.get("LLM_THINKING_BUDGET", "1024"))

LLM_SENTENCE_TEMPERATURE = float(
    os.environ.get("LLM_SENTENCE_TEMPERATURE", "0.9")
)
LLM_SENTENCE_TOP_P = float(os.environ.get("LLM_SENTENCE_TOP_P", "0.9"))
LLM_SENTENCE_PRESENCE_PENALTY = float(
    os.environ.get("LLM_SENTENCE_PRESENCE_PENALTY", "0.5")
)
LLM_SENTENCE_FREQUENCY_PENALTY = float(
    os.environ.get("LLM_SENTENCE_FREQUENCY_PENALTY", "0.5")
)
LLM_SENTENCE_MAX_TOKENS = int(
    os.environ.get("LLM_SENTENCE_MAX_TOKENS", "2048")
)
LLM_SENTENCE_TIMEOUT_SECONDS = float(
    os.environ.get("LLM_SENTENCE_TIMEOUT_SECONDS", "60")
)
LLM_EMBEDDING_MODEL = os.environ.get("LLM_EMBEDDING_MODEL", "BAAI/bge-m3")
LLM_EMBEDDING_DIMENSION = int(
    os.environ.get("LLM_EMBEDDING_DIMENSION", "1024")
)
DEDUP_THRESHOLD = float(os.environ.get("DEDUP_THRESHOLD", "0.08"))


def get_jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET_KEY")
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY is not set")
    return secret

FISH_API_KEY = os.environ.get("FISH_API_KEY", "")
FISH_API_BASE_URL = os.environ.get("FISH_API_BASE_URL", "https://api.fish.audio")
FISH_TTS_MODEL = os.environ.get("FISH_TTS_MODEL", "s3-pro-free")
FISH_REFERENCE_ID = os.environ.get(
    "FISH_REFERENCE_ID", "933563129e564b19a115bedd57b7406a"
)
FISH_TIMEOUT_SECONDS = float(os.environ.get("FISH_TIMEOUT_SECONDS", "60"))

LLM_CHAT_TEMPERATURE = float(os.environ.get("LLM_CHAT_TEMPERATURE", "0.7"))
LLM_CHAT_MAX_TOKENS = int(os.environ.get("LLM_CHAT_MAX_TOKENS", "512"))
LLM_CHAT_TIMEOUT_SECONDS = float(os.environ.get("LLM_CHAT_TIMEOUT_SECONDS", "60"))
LLM_CHAT_MAX_CONTEXT_MESSAGES = int(
    os.environ.get("LLM_CHAT_MAX_CONTEXT_MESSAGES", "40")
)
CONVERSATION_TTL_HOURS = float(os.environ.get("CONVERSATION_TTL_HOURS", "24"))

REDIS_HOST = os.environ.get("REDIS_HOST", "8.137.71.244")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))
REDIS_DB = int(os.environ.get("REDIS_DB", "0"))
REDIS_PASSWORD = os.environ.get("REDIS_PASSWORD", "")
REDIS_SOCKET_TIMEOUT_SECONDS = float(
    os.environ.get("REDIS_SOCKET_TIMEOUT_SECONDS", "5")
)
