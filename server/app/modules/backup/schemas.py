from pydantic import Field

from app.core.schemas import ApiModel


class BackupCounts(ApiModel):
    todos: int = Field(description="待办数量")
    projects: int = Field(description="项目数量")
    commands: int = Field(description="快捷命令数量")
    api_requests: int = Field(default=0, description="API 请求数量")
    notes: int = Field(description="应用文档数量")
    diagrams: int = Field(default=0, description="应用图数量")
    skills: int = Field(description="用户 Skill 数量（不含内置技能）")
    project_agents: int = Field(description="项目 AGENTS.md 数量")
    project_git: int = Field(default=0, description="项目 Git 历史提交数量")
    wiki: int = Field(default=0, description="项目 Wiki 页面数量")


class BackupSnapshotView(ApiModel):
    name: str = Field(description="快照名称（唯一标识）")
    filename: str = Field(description="快照 ZIP 文件名")
    kind: str = Field(description="快照类型：MANUAL 手动 / AUTO 自动 / PRE_RESTORE 恢复前")
    size: int = Field(description="ZIP 文件大小（字节）")
    counts: BackupCounts = Field(description="快照包含的数据数量")
    created_at: str = Field(description="创建时间（ISO 8601）")
