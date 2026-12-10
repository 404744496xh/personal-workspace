from pydantic import Field

from app.schemas.common import ApiModel


class ProjectAgentsView(ApiModel):
    project: str
    content: str
    updated_at: str | None = None


class ProjectAgentsRequest(ApiModel):
    content: str | None = Field(default=None, max_length=200_000)
