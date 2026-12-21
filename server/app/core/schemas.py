"""对外模型基类：内部 snake_case，JSON 输出 camelCase。

前端和 MCP 已经按 camelCase 写死，这一层负责转换，业务代码不用关心。
"""

from pydantic import BaseModel, ConfigDict, Field


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class ErrorDetail(ApiModel):
    """错误明细：稳定错误码 + 面向用户的中文说明。"""

    code: str = Field(
        description="稳定错误码，例如 BAD_REQUEST、UNAUTHORIZED、NOT_FOUND、CONFLICT、AI_UNAVAILABLE"
    )
    message: str = Field(description="面向用户的中文错误说明")


class ErrorResponse(ApiModel):
    """统一错误响应体。"""

    error: ErrorDetail = Field(description="错误明细")
