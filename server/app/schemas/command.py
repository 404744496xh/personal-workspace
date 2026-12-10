from pydantic import Field, field_validator

from app.schemas.common import ApiModel


class QuickCommandView(ApiModel):
    name: str
    title: str
    command: str
    note: str | None = None
    category: str | None = None
    project: str | None = None
    tags: list[str]


class QuickCommandUpsertRequest(ApiModel):
    title: str = Field(min_length=1, max_length=200)
    command: str = Field(min_length=1, max_length=5000)
    note: str | None = Field(default=None, max_length=2000)
    category: str | None = Field(default=None, max_length=32)
    project: str | None = Field(default=None, max_length=64)
    tags: list[str] | None = Field(default=None, max_length=10)
    owner: str | None = Field(default=None, max_length=64)

    @field_validator("title", "command")
    @classmethod
    def strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("不能为空")
        return stripped
