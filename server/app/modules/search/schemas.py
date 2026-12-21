"""搜索接口的对外模型。"""

from pydantic import Field

from app.core.schemas import ApiModel


class SearchHit(ApiModel):
    type: str = Field(description="命中类型：todo / project / command / note / diagram / api")
    name: str = Field(description="命中对象唯一标识")
    title: str = Field(description="命中对象标题")
    meta: str = Field(description="上下文说明：项目标题或分类信息")
    purpose: str | None = Field(default=None, description="命中对象的用途字段（文档 / 图标记为 work / study）")


class SearchResponse(ApiModel):
    q: str = Field(description="规范化后的搜索关键词")
    hits: list[SearchHit] = Field(description="命中结果（按类型固定顺序，每类最多 8 条）")
