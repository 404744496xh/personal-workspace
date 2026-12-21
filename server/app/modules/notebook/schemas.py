from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from app.core.schemas import ApiModel

ItemKind = Literal["note", "diagram"]


class NotebookFolderView(ApiModel):
    id: str = Field(description="文件夹 id")
    title: str = Field(description="文件夹名称")
    parent_id: str | None = Field(default=None, description="父文件夹 id；null 表示根目录")
    position: int = Field(default=0, description="同级排序位置")


class NotebookItemView(ApiModel):
    kind: ItemKind = Field(description="条目类型：note 学习笔记 / diagram 学习图")
    name: str = Field(description="条目唯一标识")
    title: str = Field(description="条目标题")
    folder_id: str | None = Field(default=None, description="所在文件夹 id；null 表示根目录")
    project: str | None = Field(default=None, description="兼容字段，学习条目恒为空")
    module: str | None = Field(default=None, description="兼容字段，学习条目恒为空")
    tags: list[str] = Field(description="兼容字段，学习条目恒为空列表")
    todos: list[str] = Field(description="兼容字段，学习条目恒为空列表")
    summary: str | None = Field(default=None, description="学习笔记摘要")
    excerpt: str | None = Field(default=None, description="笔记正文摘录")
    updated_at: str = Field(description="更新时间（ISO 8601）")


class NotebookTreeView(ApiModel):
    folders: list[NotebookFolderView] = Field(description="全部文件夹（扁平列表，通过 parentId 组织树）")
    items: list[NotebookItemView] = Field(description="全部学习笔记与学习图")


class NotebookFolderCreateRequest(ApiModel):
    model_config = ConfigDict(json_schema_extra={"example": {"title": "Spring 学习", "parentId": None}})

    title: str = Field(min_length=1, max_length=100, description="文件夹名称，最长 100；同父级下不可重名")
    parent_id: str | None = Field(default=None, max_length=64, description="父文件夹 id；不传或 null 表示根目录")

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("文件夹名称不能为空")
        return stripped


class NotebookFolderUpdateRequest(ApiModel):
    title: str | None = Field(default=None, min_length=1, max_length=100, description="新文件夹名称；不传保持不变")
    parent_id: str | None = Field(
        default=None, max_length=64, description="新父文件夹 id；传 null 移到根目录，不传保持不变"
    )

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("文件夹名称不能为空")
        return stripped


class NotebookItemMoveRequest(ApiModel):
    folder_id: str | None = Field(default=None, max_length=64, description="目标文件夹 id；null 表示移回根目录")


class NotebookItemPlacementView(ApiModel):
    kind: ItemKind = Field(description="条目类型：note / diagram")
    name: str = Field(description="条目唯一标识")
    folder_id: str | None = Field(default=None, description="移动后的文件夹 id；null 表示根目录")


class NotebookImportResult(ApiModel):
    folders_created: int = Field(default=0, description="新建文件夹数量")
    notes_imported: int = Field(default=0, description="导入的 Markdown 笔记数量")
    diagrams_imported: int = Field(default=0, description="导入的 Excalidraw 图数量")
    images_imported: int = Field(default=0, description="转存为附件的图片数量")
    ignored_files: int = Field(default=0, description="被忽略的不支持文件数量")
    warnings: list[str] = Field(default_factory=list, description="导入过程中的警告信息")
