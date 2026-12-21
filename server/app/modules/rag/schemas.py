from pydantic import Field

from app.core.schemas import ApiModel


class RagReindexResult(ApiModel):
    notes: int = Field(description="参与索引的文档 / 笔记数量")
    attachments: int = Field(description="参与索引的附件数量")
    chunks: int = Field(description="生成的分块总数")


class RagStats(ApiModel):
    chunks: int = Field(description="当前用户的已索引分块数")
    sources: int = Field(description="当前用户的已索引来源数（文档 / 附件）")
