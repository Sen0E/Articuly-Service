import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from . import config

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return _password_hash.verify(password, hashed)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def generate_verification_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_verification_code(email: str, code: str) -> str:
    key = config.get_jwt_secret().encode()
    message = f"{email}:{code}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def _encode(payload: dict, expires_delta: timedelta) -> str:
    data = {**payload, "exp": datetime.now(timezone.utc) + expires_delta}
    return jwt.encode(data, config.get_jwt_secret(), algorithm=config.JWT_ALGORITHM)


def create_access_token(user_id: int) -> tuple[str, int]:
    expires = timedelta(minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES)
    token = _encode({"sub": str(user_id), "type": "access"}, expires)
    return token, int(expires.total_seconds())


def create_refresh_token(user_id: int) -> tuple[str, datetime]:
    expires = timedelta(days=config.REFRESH_TOKEN_EXPIRE_DAYS)
    token = _encode(
        {"sub": str(user_id), "type": "refresh", "jti": uuid.uuid4().hex},
        expires,
    )
    return token, datetime.now(timezone.utc) + expires


def decode_token(token: str, expected_type: str) -> dict:
    payload = jwt.decode(token, config.get_jwt_secret(), algorithms=[config.JWT_ALGORITHM])
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("unexpected token type")
    return payload
