"""项目架构页的对外模型。"""

from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from app.core.schemas import ApiModel

MAX_HTML_CHARS = 4_000_000
KINDS = ("overview", "domain", "flow", "state", "module", "data", "schema")


class WikiPageView(ApiModel):
    name: str = Field(description="页面唯一标识")
    project: str = Field(description="所属项目的 name")
    slug: str = Field(description="页面 slug（如 overview / doc-xxx / flow-xxx）")
    title: str = Field(description="页面标题")
    kind: str = Field(description="页面类型：overview / domain / flow / state / module / data / schema 或文档 / 流程图 / 状态图")
    module: str | None = Field(default=None, description="归属业务域（模块）")
    summary: str | None = Field(default=None, description="页面摘要")
    html: str = Field(description="页面 HTML 正文")
    repo: str | None = Field(default=None, description="生成该页面的仓库 id")
    revision: str | None = Field(default=None, description="生成时的仓库提交 revision")
    generated_at: str = Field(description="生成时间（ISO 8601）")
    updated_at: str = Field(description="更新时间（ISO 8601）")


class WikiPageSummaryView(ApiModel):
    name: str = Field(description="页面唯一标识")
    project: str = Field(description="所属项目的 name")
    slug: str = Field(description="页面 slug")
    title: str = Field(description="页面标题")
    kind: str = Field(description="页面类型")
    module: str | None = Field(default=None, description="归属业务域（模块）")
    summary: str | None = Field(default=None, description="页面摘要")
    repo: str | None = Field(default=None, description="生成该页面的仓库 id")
    revision: str | None = Field(default=None, description="生成时的仓库提交 revision")
    generated_at: str = Field(description="生成时间（ISO 8601）")
    updated_at: str = Field(description="更新时间（ISO 8601）")


class WikiGenerateRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {"repoId": "repo_xxx", "scope": "all", "mode": "incremental"}
        }
    )

    repo_id: str | None = Field(default=None, max_length=64, description="项目仓库 id；不传时自动选择第一个配置了 localPath 的仓库")
    scope: str = Field(
        default="all",
        max_length=16,
        description="生成范围：all / diagrams / docs / flows / overview / states；mode=incremental 时忽略",
    )
    mode: Literal["full", "incremental"] = Field(
        default="full",
        description="full 全量生成；incremental 按代码变更增量更新（无历史规划 / 非 git / 无法归属变更时自动回退全量）",
    )


class WikiStatusView(ApiModel):
    project: str = Field(description="项目 name")
    repo: str = Field(description="仓库 id（未指定时为首个可用仓库）")
    current_revision: str | None = Field(default=None, description="仓库当前 HEAD revision")
    wiki_revision: str | None = Field(default=None, description="Wiki 已生成版本 revision")
    stale: bool = Field(description="仓库是否有新提交需要更新 Wiki")
    dirty: bool = Field(default=False, description="仓库工作区是否有未提交改动（Wiki 只读取已提交代码）")
    changed_files: list[str] = Field(default_factory=list, description="自 Wiki 版本以来变更的文件列表")
    changed_count: int = Field(default=0, description="变更文件数量")
    reason: str = Field(
        description="状态原因：up_to_date / stale / no_pages / not_git / no_baseline / diff_unavailable"
    )
    has_pages: bool = Field(default=False, description="是否已有 Wiki 页面")
    page_count: int = Field(default=0, description="已有 Wiki 页面数量")


class WikiJobView(ApiModel):
    id: str = Field(description="任务 id")
    project: str = Field(description="项目 name")
    status: str = Field(description="任务状态：queued / running / done / failed / cancelled")
    stage: str = Field(description="当前阶段说明（如规划、生成页面、已中断）")
    done: int = Field(description="已完成数量")
    total: int = Field(description="总数量")
    current: str | None = Field(default=None, description="当前正在处理的事项")
    pages: list[dict] = Field(default_factory=list, description="各页面生成状态列表")
    error: str = Field(description="失败原因（无失败时为空串）")
    started_at: str = Field(description="开始时间（ISO 8601）")
    updated_at: str = Field(description="最近更新时间（ISO 8601）")


class WikiPageUpsertRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "考试模块说明",
                "html": "<html><body><h1>考试模块</h1></body></html>",
                "kind": "module",
                "module": "考试",
            }
        }
    )

    title: str = Field(min_length=1, max_length=200, description="页面标题，必填，最长 200")
    html: str = Field(min_length=1, max_length=MAX_HTML_CHARS, description="页面 HTML 正文，必填，上限 4MB")
    kind: str = Field(
        default="module",
        max_length=16,
        description="页面类型：overview / domain / flow / state / module / data / schema",
    )
    module: str | None = Field(default=None, max_length=32, description="归属业务域 / 模块")
    summary: str | None = Field(default=None, max_length=1000, description="页面摘要")
    repo: str | None = Field(default=None, max_length=64, description="关联仓库 id")
    revision: str | None = Field(default=None, max_length=64, description="关联仓库 revision")

    @field_validator("title", "html")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("不能为空")
        return value

    @field_validator("kind")
    @classmethod
    def known_kind(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in KINDS:
            raise ValueError(f"kind 只能是 {' / '.join(KINDS)}")
        return normalized
