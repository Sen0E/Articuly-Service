from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserOut(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "email": "user@example.com",
                    "created_at": "2026-12-18T13:36:03.471862+08:00",
                }
            ]
        },
    )

    id: int = Field(description="用户 ID")
    email: str = Field(description="用户邮箱")
    created_at: datetime = Field(description="注册时间")
