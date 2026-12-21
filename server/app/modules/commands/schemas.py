from pydantic import ConfigDict, Field, field_validator

from app.core.schemas import ApiModel


class QuickCommandView(ApiModel):
    name: str = Field(description="命令唯一标识（服务端生成）")
    title: str = Field(description="命令标题")
    command: str = Field(description="命令内容（可一键复制）")
    note: str | None = Field(default=None, description="备注说明")
    category: str | None = Field(default=None, description="分类")
    project: str | None = Field(default=None, description="关联项目的 name")
    tags: list[str] = Field(description="标签列表")


class QuickCommandUpsertRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "查看端口占用",
                "command": "netstat -ano | findstr :8000",
                "note": "Windows 查端口",
                "category": "系统",
                "project": None,
                "tags": ["windows"],
            }
        }
    )

    title: str = Field(min_length=1, max_length=200, description="命令标题，必填，最长 200")
    command: str = Field(min_length=1, max_length=5000, description="命令内容，必填，最长 5000")
    note: str | None = Field(default=None, max_length=2000, description="备注说明，最长 2000")
    category: str | None = Field(default=None, max_length=32, description="分类，最长 32")
    project: str | None = Field(
        default=None, max_length=64, description="关联项目的 name；非空时必须指向当前用户的项目，否则 404"
    )
    tags: list[str] | None = Field(default=None, max_length=10, description="标签列表，最多 10 个")
    owner: str | None = Field(default=None, max_length=64, description="保留字段，服务端以当前登录身份为准")

    @field_validator("title", "command")
    @classmethod
    def strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("不能为空")
        return stripped
