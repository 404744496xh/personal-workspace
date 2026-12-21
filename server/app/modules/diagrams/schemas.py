from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from app.core.schemas import ApiModel

MAX_SCENE = 6_000_000


class DiagramView(ApiModel):
    name: str = Field(description="图唯一标识（服务端生成）")
    title: str = Field(description="图标题")
    scene: str = Field(description="Excalidraw 场景 JSON 文本（.excalidraw 文件内容）")
    project: str | None = Field(default=None, description="关联项目的 name")
    module: str | None = Field(default=None, description="关联项目模块（仅在 project 非空时保留）")
    todos: list[str] = Field(description="关联待办的 name 列表")
    purpose: str = Field(default="work", description="用途：work 应用图 / study 学习图")
    updated_at: str = Field(description="更新时间（ISO 8601）")


class DiagramSummaryView(ApiModel):
    name: str = Field(description="图唯一标识")
    title: str = Field(description="图标题")
    project: str | None = Field(default=None, description="关联项目的 name")
    module: str | None = Field(default=None, description="关联项目模块")
    todos: list[str] = Field(description="关联待办的 name 列表")
    purpose: str = Field(default="work", description="用途：work 应用图 / study 学习图")
    updated_at: str = Field(description="更新时间（ISO 8601）")


class DiagramUpsertRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "考试模块 ER 图",
                "scene": '{"type":"excalidraw","version":2,"elements":[],"appState":{}}',
                "project": "培训系统",
                "module": "考试",
                "todos": [],
                "purpose": "work",
            }
        }
    )

    title: str = Field(min_length=1, max_length=200, description="图标题，必填")
    scene: str | None = Field(
        default=None, max_length=MAX_SCENE, description="Excalidraw 场景 JSON 文本，最大 6MB"
    )
    project: str | None = Field(default=None, max_length=64, description="关联项目的 name")
    module: str | None = Field(default=None, max_length=32, description="关联项目模块标签")
    todos: list[str] | None = Field(default=None, max_length=50, description="关联待办 name 列表，最多 50 个")
    purpose: Literal["work", "study"] | None = Field(
        default=None, description="用途：work 应用图（默认）/ study 学习图"
    )

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("标题不能为空")
        return stripped

    @field_validator("todos")
    @classmethod
    def validate_todos(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for item in value:
            if len(item.strip()) > 64:
                raise ValueError("待办标识不能超过 64 个字符")
        return value


class DiagramUpdateRequest(ApiModel):
    """局部更新：未出现的字段保持不变，显式传空清除关联。"""

    title: str | None = Field(default=None, min_length=1, max_length=200, description="图标题；不传保持不变")
    scene: str | None = Field(
        default=None, max_length=MAX_SCENE, description="Excalidraw 场景 JSON；不传不覆盖原有场景"
    )
    project: str | None = Field(default=None, max_length=64, description="关联项目 name；传 null 清除关联")
    module: str | None = Field(default=None, max_length=32, description="关联模块；传 null 清除")
    todos: list[str] | None = Field(default=None, max_length=50, description="关联待办 name 列表；传 null 清空")
    purpose: Literal["work", "study"] | None = Field(default=None, description="用途（兼容字段）")

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("标题不能为空")
        return stripped

    @field_validator("todos")
    @classmethod
    def validate_todos(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for item in value:
            if len(item.strip()) > 64:
                raise ValueError("待办标识不能超过 64 个字符")
        return value
