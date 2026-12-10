from pydantic import Field, field_validator

from app.schemas.common import ApiModel


class NoteView(ApiModel):
    name: str
    title: str
    content: str
    summary: str | None = None
    tags: list[str]
    project: str | None = None
    module: str | None = None
    todos: list[str]
    updated_at: str
    post: str | None = None


class NoteSummaryView(ApiModel):
    name: str
    title: str
    excerpt: str
    summary: str | None = None
    tags: list[str]
    project: str | None = None
    module: str | None = None
    todos: list[str]
    updated_at: str
    post: str | None = None


class NoteUpsertRequest(ApiModel):
    title: str = Field(min_length=1, max_length=200)
    content: str | None = Field(default=None, max_length=200_000)
    summary: str | None = Field(default=None, max_length=1000)
    tags: list[str] | None = Field(default=None, max_length=10)
    project: str | None = Field(default=None, max_length=64)
    module: str | None = Field(default=None, max_length=32)
    todos: list[str] | None = Field(default=None, max_length=50)
    owner: str | None = Field(default=None, max_length=64)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("标题不能为空")
        return stripped


class AiEditRequest(ApiModel):
    title: str | None = None
    content: str
    instruction: str


class AiEditResult(ApiModel):
    content: str


class NoteSummaryRequest(ApiModel):
    title: str | None = None
    content: str
    note: str | None = None


class NoteSummaryResult(ApiModel):
    summary: str
