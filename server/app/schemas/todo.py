from typing import Literal

from pydantic import Field, field_validator

from app.schemas.common import ApiModel


class TodoView(ApiModel):
    name: str
    title: str
    detail: str
    priority: str
    project: str | None = None
    module: str | None = None
    project_status: str | None = None
    reporter: str | None = None
    due_date: str | None = None
    completed: bool
    completed_at: str | None = None
    dismissed: bool
    dismissed_at: str | None = None
    pinned: bool
    recurrence: str
    auto_generated: bool = False
    created_at: str | None = None
    source: str


class TodoListResponse(ApiModel):
    items: list[TodoView]
    total: int
    page: int
    size: int


class TodoUpsertRequest(ApiModel):
    title: str = Field(min_length=1, max_length=200)
    detail: str | None = Field(default=None, max_length=5000)
    priority: Literal["HIGH", "MEDIUM", "LOW"]
    project: str | None = Field(default=None, max_length=64)
    module: str | None = Field(default=None, max_length=32)
    reporter: str | None = Field(default=None, max_length=64)
    due_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    completed: bool | None = None
    dismissed: bool | None = None
    pinned: bool | None = None
    recurrence: Literal["NONE", "DAILY", "WEEKLY", "MONTHLY", "YEARLY"] | None = None
    created_at: str | None = Field(default=None, max_length=40)
    owner: str | None = Field(default=None, max_length=64)
    source: Literal["USER", "AGENT"] | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("标题不能为空")
        return stripped
