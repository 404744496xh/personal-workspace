from pydantic import Field, field_validator

from app.schemas.common import ApiModel


class SkillFileView(ApiModel):
    path: str
    size: int
    content_type: str
    text: bool
    content: str


class SkillSummaryView(ApiModel):
    name: str
    title: str
    slug: str
    description: str | None = None
    projects: list[str]
    tags: list[str]
    file_count: int
    total_size: int
    source: str | None = None
    updated_at: str


class SkillView(SkillSummaryView):
    content: str
    files: list[SkillFileView]


class SkillUpsertRequest(ApiModel):
    title: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=1000)
    content: str | None = Field(default=None, max_length=200_000)
    projects: list[str] | None = Field(default=None, max_length=200)
    tags: list[str] | None = Field(default=None, max_length=20)
    owner: str | None = Field(default=None, max_length=64)

    @field_validator("title", "slug")
    @classmethod
    def strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("不能为空")
        return stripped


class SkillProjectsRequest(ApiModel):
    projects: list[str] | None = None


class SkillImportSkip(ApiModel):
    slug: str
    title: str
    reason: str


class SkillImportResult(ApiModel):
    total: int
    imported: list[SkillSummaryView]
    skipped: list[SkillImportSkip]
