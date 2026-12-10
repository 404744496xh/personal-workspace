from typing import Literal

from pydantic import Field, field_validator

from app.schemas.common import ApiModel

ProjectStatus = Literal[
    "NOT_STARTED", "DEV", "TEST", "RELEASED", "MAINTENANCE", "ARCHIVED", "ACCEPTED"
]


class StatusChangeView(ApiModel):
    status: str
    started_at: str | None = None


class ProjectView(ApiModel):
    name: str
    title: str
    modules: list[str]
    status: str
    note: str | None = None
    links: list[str]
    tags: list[str]
    status_history: list[StatusChangeView]
    source: str
    report_excluded: bool


class StatusChangeRequest(ApiModel):
    status: ProjectStatus
    started_at: str = Field(min_length=1, max_length=40)


class ProjectUpsertRequest(ApiModel):
    title: str = Field(min_length=1, max_length=200)
    modules: list[str] | None = Field(default=None, max_length=20)
    status: ProjectStatus | None = None
    status_history: list[StatusChangeRequest] | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=2000)
    links: list[str] | None = Field(default=None, max_length=20)
    tags: list[str] | None = Field(default=None, max_length=10)
    report_excluded: bool | None = None
    owner: str | None = Field(default=None, max_length=64)
    source: Literal["USER", "AGENT"] | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("标题不能为空")
        return stripped

    @field_validator("modules")
    @classmethod
    def validate_modules(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for module in value:
            if not module.strip():
                raise ValueError("标签不能为空")
            if len(module.strip()) > 32:
                raise ValueError("单个标签不能超过 32 个字符")
        return value

    @field_validator("links")
    @classmethod
    def validate_links(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for link in value:
            if not link.strip():
                raise ValueError("链接不能为空")
            if len(link.strip()) > 2000:
                raise ValueError("单个链接不能超过 2000 个字符")
        return value

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for tag in value:
            if not tag.strip():
                raise ValueError("标签不能为空")
            if len(tag.strip()) > 32:
                raise ValueError("单个标签不能超过 32 个字符")
        return value


class ModuleRenameRequest(ApiModel):
    # "from" 是 Python 关键字，用别名对外保持一致
    from_module: str = Field(alias="from", min_length=1, max_length=32)
    to: str = Field(min_length=1, max_length=32)
