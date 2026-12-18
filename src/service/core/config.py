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


def get_jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET_KEY")
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY is not set")
    return secret
