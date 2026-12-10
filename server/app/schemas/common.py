"""对外模型基类：内部 snake_case，JSON 输出 camelCase。

前端和 MCP 已经按 camelCase 写死，这一层负责转换，业务代码不用关心。
"""

from pydantic import BaseModel, ConfigDict


def to_camel(value: str) -> str:
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )
