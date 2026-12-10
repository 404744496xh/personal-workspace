from pydantic import Field

from app.schemas.common import ApiModel


class SearchHit(ApiModel):
    type: str
    name: str
    title: str
    meta: str


class SearchResponse(ApiModel):
    q: str
    hits: list[SearchHit]


class ChangeItem(ApiModel):
    seq: int
    kind: str
    name: str
    deleted: bool
    updated_at: str
    payload: dict | None = None


class ChangesResponse(ApiModel):
    cursor: int | None = None
    oldest_seq: int | None = None
    has_more: bool
    changes: list[ChangeItem]


class ReportRequest(ApiModel):
    view: str = Field(min_length=1)
    start: str = Field(min_length=1)
    end: str = Field(min_length=1)


class ReportResponse(ApiModel):
    title: str
    content: str
    todo: str = ""
