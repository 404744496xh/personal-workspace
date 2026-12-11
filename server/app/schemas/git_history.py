import re
from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.common import ApiModel

HASH_PATTERN = re.compile(r"^[0-9a-fA-F]{7,64}$")
MAX_COMMITS = 2000


class GitCommit(ApiModel):
    hash: str = Field(min_length=7, max_length=64)
    parents: list[str] = Field(default_factory=list, max_length=20)
    author: str = Field(default="", max_length=100)
    authored_at: str = Field(min_length=10, max_length=40)
    subject: str = Field(default="", max_length=500)
    refs: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("hash")
    @classmethod
    def validate_hash(cls, value: str) -> str:
        value = value.strip().lower()
        if not HASH_PATTERN.fullmatch(value):
            raise ValueError("提交 hash 格式不合法")
        return value

    @field_validator("parents")
    @classmethod
    def validate_parents(cls, value: list[str]) -> list[str]:
        result: list[str] = []
        for item in value:
            parent = item.strip().lower()
            if not HASH_PATTERN.fullmatch(parent):
                raise ValueError("父提交 hash 格式不合法")
            if parent not in result:
                result.append(parent)
        return result

    @field_validator("authored_at")
    @classmethod
    def validate_authored_at(cls, value: str) -> str:
        text = value.strip()
        try:
            datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError("提交时间格式不合法") from error
        return text


class GitHistoryView(ApiModel):
    project: str
    imported_at: str | None = None
    commits: list[GitCommit] = Field(default_factory=list)


class GitHistoryRequest(ApiModel):
    commits: list[GitCommit] = Field(default_factory=list, max_length=MAX_COMMITS)
