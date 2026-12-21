"""变更同步接口的对外模型。"""

from pydantic import Field

from app.core.schemas import ApiModel


class ChangeItem(ApiModel):
    seq: int = Field(description="单调递增的变更序号（游标）")
    kind: str = Field(description="变更对象类型：todo / project / note")
    name: str = Field(description="变更对象唯一标识")
    deleted: bool = Field(description="是否为删除操作")
    updated_at: str = Field(description="变更时间（ISO 8601）")
    payload: dict | None = Field(default=None, description="变更后的对象数据；deleted=true 时为 null")


class ChangesResponse(ApiModel):
    cursor: int | None = Field(default=None, description="当前返回的最大 seq，下一次拉取可传给 since")
    oldest_seq: int | None = Field(default=None, description="仍保留的最旧 seq；小于它表示日志已被清理")
    has_more: bool = Field(description="是否还有更多变更可拉取")
    changes: list[ChangeItem] = Field(description="变更列表，按 seq 升序")
