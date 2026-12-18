from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class SendCodeRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"email": "user@example.com"}]})

    email: EmailStr = Field(description="接收验证码的邮箱，任意邮箱均可")


class RegisterRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "email": "user@example.com",
                    "password": "password123",
                    "code": "123456",
                }
            ]
        }
    )

    email: EmailStr = Field(description="注册邮箱，任意邮箱均可，统一转为小写")
    password: str = Field(min_length=8, max_length=128, description="密码，8-128 位")
    code: str = Field(pattern=r"^\d{6}$", description="邮箱收到的 6 位验证码")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"email": "user@example.com", "password": "password123"}]}
    )

    email: EmailStr = Field(description="注册邮箱")
    password: str = Field(description="登录密码")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class RefreshRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"refresh_token": "eyJhbGciOiJIUzI1NiIs..."}]}
    )

    refresh_token: str = Field(description="登录或上次刷新返回的 refresh_token")


class TokenResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "access_token": "eyJhbGciOiJIUzI1NiIs...",
                    "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
                    "token_type": "bearer",
                    "expires_in": 1800,
                }
            ]
        }
    )

    access_token: str = Field(description="访问令牌，放在 Authorization: Bearer <token> 中")
    refresh_token: str = Field(description="刷新令牌，用于换取新的 token 对")
    token_type: str = Field(default="bearer", description="令牌类型")
    expires_in: int = Field(description="access_token 有效期（秒）")
