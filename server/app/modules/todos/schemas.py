from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from app.core.schemas import ApiModel


class TodoView(ApiModel):
    name: str = Field(description="待办唯一标识（服务端生成）")
    title: str = Field(description="待办标题")
    detail: str = Field(description="详细说明")
    priority: str = Field(description="优先级：HIGH / MEDIUM / LOW")
    project: str | None = Field(default=None, description="关联项目的 name")
    module: str | None = Field(default=None, description="关联项目模块（标签）")
    project_status: str | None = Field(default=None, description="关联项目当前生命周期状态")
    reporter: str | None = Field(default=None, description="提出人或负责人")
    due_date: str | None = Field(default=None, description="截止日期，格式 YYYY-MM-DD")
    completed: bool = Field(description="是否已完成")
    completed_at: str | None = Field(default=None, description="完成时间（ISO 8601）")
    dismissed: bool = Field(description="是否标记为「不用处理」")
    dismissed_at: str | None = Field(default=None, description="标记不用处理的时间（ISO 8601）")
    pinned: bool = Field(description="是否置顶")
    recurrence: str = Field(description="循环规则：NONE / DAILY / WEEKLY / MONTHLY / YEARLY")
    auto_generated: bool = Field(
        default=False, description="是否由循环规则自动生成（自动生成项完成时不会再次生成）"
    )
    created_at: str | None = Field(default=None, description="创建时间（ISO 8601）")
    source: str = Field(description="来源：USER / AGENT")


class TodoListResponse(ApiModel):
    items: list[TodoView] = Field(description="当前页待办列表")
    total: int = Field(description="符合筛选条件的总条数")
    page: int = Field(description="当前页码（从 1 开始）")
    size: int = Field(description="每页条数")


class TodoUpsertRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "完成考试详情页",
                "detail": "支持导出",
                "priority": "HIGH",
                "project": "培训系统",
                "module": "考试",
                "reporter": "张三",
                "dueDate": "2026-12-15",
                "recurrence": "NONE",
            }
        }
    )

    title: str = Field(min_length=1, max_length=200, description="待办标题，必填，去首尾空白后不能为空")
    detail: str | None = Field(default=None, max_length=5000, description="详细说明，最长 5000 字符")
    priority: Literal["HIGH", "MEDIUM", "LOW"] = Field(description="优先级：HIGH / MEDIUM / LOW")
    project: str | None = Field(default=None, max_length=64, description="关联项目的 name")
    module: str | None = Field(default=None, max_length=32, description="关联项目的模块标签，仅在 project 非空时保留")
    reporter: str | None = Field(default=None, max_length=64, description="提出人或负责人")
    due_date: str | None = Field(
        default=None,
        pattern=r"^\d{4}-\d{2}-\d{2}$",
        description="截止日期，格式 YYYY-MM-DD；循环任务必填",
    )
    completed: bool | None = Field(
        default=None, description="是否已完成；与 dismissed 互斥，完成 / 取消完成会触发循环规则"
    )
    dismissed: bool | None = Field(default=None, description="是否标记为不用处理；与 completed 互斥")
    pinned: bool | None = Field(default=None, description="是否置顶")
    recurrence: Literal["NONE", "DAILY", "WEEKLY", "MONTHLY", "YEARLY"] | None = Field(
        default=None, description="循环规则，默认 NONE；循环任务必须有截止日期"
    )
    created_at: str | None = Field(default=None, max_length=40, description="创建时间（ISO 8601，可选）")
    owner: str | None = Field(default=None, max_length=64, description="保留字段，服务端以当前登录身份为准")
    source: Literal["USER", "AGENT"] | None = Field(
        default=None, description="来源：USER / AGENT；AGENT 只允许创建时标记为已完成"
    )

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("标题不能为空")
        return stripped
