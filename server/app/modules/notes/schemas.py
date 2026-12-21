from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from app.core.schemas import ApiModel


class NoteView(ApiModel):
    name: str = Field(description="文档唯一标识（服务端生成）")
    title: str = Field(description="文档标题")
    content: str = Field(description="Markdown 正文")
    summary: str | None = Field(default=None, description="AI 摘要（可选）")
    tags: list[str] = Field(description="标签列表")
    project: str | None = Field(default=None, description="关联项目的 name")
    module: str | None = Field(default=None, description="关联项目模块")
    todos: list[str] = Field(description="关联待办的 name 列表")
    purpose: str = Field(default="work", description="用途：work 应用文档 / study 学习笔记")
    updated_at: str = Field(description="更新时间（ISO 8601）")


class NoteSummaryView(ApiModel):
    name: str = Field(description="文档唯一标识")
    title: str = Field(description="文档标题")
    excerpt: str = Field(description="正文摘录（约 220 字）")
    summary: str | None = Field(default=None, description="AI 摘要")
    tags: list[str] = Field(description="标签列表")
    project: str | None = Field(default=None, description="关联项目的 name")
    module: str | None = Field(default=None, description="关联项目模块")
    todos: list[str] = Field(description="关联待办的 name 列表")
    purpose: str = Field(default="work", description="用途：work 应用文档 / study 学习笔记")
    updated_at: str = Field(description="更新时间（ISO 8601）")


class NoteUpsertRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "考试模块设计说明",
                "content": "# 设计\n...",
                "summary": "说明考试模块的核心流程",
                "tags": ["设计"],
                "project": "培训系统",
                "module": "考试",
                "todos": [],
                "purpose": "work",
            }
        }
    )

    title: str = Field(min_length=1, max_length=200, description="文档标题，必填，最长 200")
    content: str | None = Field(default=None, max_length=200_000, description="Markdown 正文，最长 200000 字符")
    summary: str | None = Field(default=None, max_length=1000, description="摘要，最长 1000 字符")
    tags: list[str] | None = Field(default=None, max_length=10, description="标签列表，最多 10 个，单个最长 32")
    project: str | None = Field(default=None, max_length=64, description="关联项目的 name")
    module: str | None = Field(default=None, max_length=32, description="关联项目模块")
    todos: list[str] | None = Field(default=None, max_length=50, description="关联待办 name 列表，最多 50 个")
    owner: str | None = Field(default=None, max_length=64, description="保留字段，服务端以当前登录身份为准")
    purpose: Literal["work", "study"] | None = Field(
        default=None, description="用途：work 应用文档（默认）/ study 学习笔记（只保留标题 / 正文 / 摘要）"
    )

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("标题不能为空")
        return stripped

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for tag in value:
            if len(tag.strip()) > 32:
                raise ValueError("单个标签不能超过 32 个字符")
        return value

    @field_validator("todos")
    @classmethod
    def validate_todos(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for item in value:
            if len(item.strip()) > 64:
                raise ValueError("待办标识不能超过 64 个字符")
        return value


class AiEditRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "考试模块设计说明",
                "content": "原文...",
                "instruction": "把语言改得更简洁，保留技术细节",
                "note": "note_xxx",
            }
        }
    )

    title: str | None = Field(default=None, description="文档标题（可选，作为 AI 背景）")
    content: str = Field(description="待改写的 Markdown 正文")
    instruction: str = Field(description="修改要求 / 指令，去首尾空白后不能为空")
    note: str | None = Field(default=None, description="文档 name；传入时后端会补充所属项目、模块、标签与待办作为背景")


class AiEditResult(ApiModel):
    content: str = Field(description="AI 改写后的 Markdown 正文")


class NoteSummaryRequest(ApiModel):
    title: str | None = Field(default=None, description="文档标题（可选）")
    content: str = Field(description="需要生成摘要的正文")
    note: str | None = Field(default=None, description="文档 name；传入时生成后会回写该文档的 summary 字段")


class NoteSummaryResult(ApiModel):
    summary: str = Field(description="生成的摘要文本")


class AiImportRow(ApiModel):
    project: str = Field(default="", description="项目名称（模型推断）")
    module: str = Field(default="", description="模块名称（模型推断）")
    title: str = Field(description="待办标题")
    detail: str | None = Field(default=None, description="待办详情")
    created_at: str | None = Field(default=None, description="创建时间（若文本提及）")
    reporter: str | None = Field(default=None, description="负责人 / 提出人（若文本提及）")


class AiImportResponse(ApiModel):
    rows: list[AiImportRow] = Field(description="拆解出的待办草稿列表")


class AiImportRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "text": "本周需要完成考试详情页，张三负责；下周上线课程列表导出。",
                "project": "培训系统",
            }
        }
    )

    text: str | None = Field(default=None, description="待拆解的自然语言文本，必填且最长 20000 字符")
    project: str | None = Field(default=None, description="可选项目名称，作为拆解背景")
