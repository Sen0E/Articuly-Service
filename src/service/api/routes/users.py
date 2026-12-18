from fastapi import APIRouter, Depends

from ...schemas import UserOut
from ..deps import get_current_user

router = APIRouter(prefix="/users", tags=["users"])


@router.get(
    "/me",
    response_model=UserOut,
    summary="获取当前用户信息",
    description="通过 Authorization: Bearer <access_token> 获取当前登录用户信息。",
    responses={401: {"description": "未提供 token 或 access_token 无效/已过期"}},
)
def me(user: dict = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)
