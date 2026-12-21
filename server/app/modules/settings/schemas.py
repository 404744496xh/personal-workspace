"""按用户的工作台设置：快捷键、AI 接口、报告模板与自动生成时间。

默认值和归一化规则与插件 SettingsService 一致。
"""

from pydantic import Field

from app.core.schemas import ApiModel
from app.modules.reports.defaults import (
    MONTH_TEMPLATE,
    REQUIREMENTS,
    WEEK_TEMPLATE,
    YEAR_TEMPLATE,
)

DEFAULT_COLLAPSE = "z+d+v"
DEFAULT_QUICK_TODO = "n+t"
DEFAULT_SEARCH = "s+s"
DEFAULT_PREV_NAV = "["
DEFAULT_NEXT_NAV = "]"
DEFAULT_TIME = "18:00"
DEFAULT_BACKUP_TIME = "03:00"
DEFAULT_BACKUP_KEEP = 7


class AiModelConfig(ApiModel):
    id: str = Field(default="", description="模型配置 id；为空时服务端自动生成")
    name: str = Field(default="", description="展示名称；为空时使用模型名兜底")
    base_url: str = Field(default="", description="OpenAI 兼容接口 Base URL")
    model: str = Field(default="", description="模型名称")
    api_key: str = Field(default="", description="API Key（仅保存在当前用户设置中）")


class WorkspaceSettingsView(ApiModel):
    collapse_shortcut: str = Field(description="折叠 / 展开侧栏快捷键")
    quick_todo_shortcut: str = Field(description="快速新建待办快捷键")
    search_shortcut: str = Field(description="全局搜索快捷键")
    prev_nav_shortcut: str = Field(description="切换到上一个模块快捷键")
    next_nav_shortcut: str = Field(description="切换到下一个模块快捷键")
    ai_base_url: str = Field(description="兼容字段：当前模型的 Base URL")
    ai_model: str = Field(description="兼容字段：当前模型名称")
    ai_api_key: str = Field(description="兼容字段：当前模型 API Key")
    ai_models: list[AiModelConfig] = Field(description="AI 模型配置列表（最多 10 个）")
    current_model_id: str = Field(description="当前选中的模型 id")
    ai_feature_models: dict[str, str] = Field(
        description="各 AI 功能指定模型 id：键为 report / todo_import / note_edit / note_summary / wiki / api_chat；未配置跟随当前模型"
    )
    report_owner_name: str = Field(description="报告抬头：汇报人")
    report_group_name: str = Field(description="报告抬头：团队 / 组别")
    report_requirements: str = Field(description="报告通用写作要求")
    week_template: str = Field(description="周报模板")
    month_template: str = Field(description="月报模板")
    year_template: str = Field(description="年终总结模板")
    auto_weekly_enabled: bool = Field(description="是否开启自动周报")
    auto_weekly_day: int = Field(description="自动周报触发日（周几，1–7）")
    auto_weekly_time: str = Field(description="自动周报触发时间 HH:MM")
    auto_weekly_todo: str = Field(description="自动周报生成的待办标题")
    auto_monthly_enabled: bool = Field(description="是否开启自动月报")
    auto_monthly_day: int = Field(description="自动月报触发日（0 表示当月最后一个工作日）")
    auto_monthly_time: str = Field(description="自动月报触发时间 HH:MM")
    auto_monthly_todo: str = Field(description="自动月报生成的待办标题")
    auto_yearly_enabled: bool = Field(description="是否开启自动年终总结")
    auto_yearly_month: int = Field(description="自动年终总结触发月份（1–12）")
    auto_yearly_day: int = Field(description="自动年终总结触发日（1–31）")
    auto_yearly_time: str = Field(description="自动年终总结触发时间 HH:MM")
    auto_yearly_todo: str = Field(description="自动年终总结生成的待办标题")
    auto_backup_enabled: bool = Field(description="是否开启自动备份")
    auto_backup_time: str = Field(description="自动备份触发时间 HH:MM")
    auto_backup_keep: int = Field(description="自动备份保留份数")


class WorkspaceSettingsRequest(ApiModel):
    collapse_shortcut: str | None = Field(default=None, description="折叠 / 展开侧栏快捷键（最长 32）")
    quick_todo_shortcut: str | None = Field(default=None, description="快速新建待办快捷键（最长 32）")
    search_shortcut: str | None = Field(default=None, description="全局搜索快捷键（最长 32）")
    prev_nav_shortcut: str | None = Field(default=None, description="上一个模块快捷键（最长 32）")
    next_nav_shortcut: str | None = Field(default=None, description="下一个模块快捷键（最长 32）")
    ai_base_url: str | None = Field(default=None, description="兼容字段：当前模型 Base URL")
    ai_model: str | None = Field(default=None, description="兼容字段：当前模型名称")
    ai_api_key: str | None = Field(default=None, description="兼容字段：当前模型 API Key")
    ai_models: list[AiModelConfig] | None = Field(default=None, description="AI 模型配置列表，最多 10 个")
    current_model_id: str | None = Field(default=None, description="当前选中的模型 id")
    ai_feature_models: dict[str, str] | None = Field(
        default=None, description="功能到模型 id 的分配，键仅支持 report / todo_import / note_edit / note_summary / wiki / api_chat"
    )
    report_owner_name: str | None = Field(default=None, description="报告抬头：汇报人")
    report_group_name: str | None = Field(default=None, description="报告抬头：团队 / 组别")
    report_requirements: str | None = Field(default=None, description="报告通用写作要求")
    week_template: str | None = Field(default=None, description="周报模板")
    month_template: str | None = Field(default=None, description="月报模板")
    year_template: str | None = Field(default=None, description="年终总结模板")
    auto_weekly_enabled: bool | None = Field(default=None, description="是否开启自动周报")
    auto_weekly_day: int | None = Field(default=None, description="自动周报触发日（周几，1–7）")
    auto_weekly_time: str | None = Field(default=None, description="自动周报触发时间 HH:MM")
    auto_weekly_todo: str | None = Field(default=None, description="自动周报生成的待办标题")
    auto_monthly_enabled: bool | None = Field(default=None, description="是否开启自动月报")
    auto_monthly_day: int | None = Field(default=None, description="自动月报触发日（0 表示当月最后一个工作日）")
    auto_monthly_time: str | None = Field(default=None, description="自动月报触发时间 HH:MM")
    auto_monthly_todo: str | None = Field(default=None, description="自动月报生成的待办标题")
    auto_yearly_enabled: bool | None = Field(default=None, description="是否开启自动年终总结")
    auto_yearly_month: int | None = Field(default=None, description="自动年终总结触发月份（1–12）")
    auto_yearly_day: int | None = Field(default=None, description="自动年终总结触发日（1–31）")
    auto_yearly_time: str | None = Field(default=None, description="自动年终总结触发时间 HH:MM")
    auto_yearly_todo: str | None = Field(default=None, description="自动年终总结生成的待办标题")
    auto_backup_enabled: bool | None = Field(default=None, description="是否开启自动备份")
    auto_backup_time: str | None = Field(default=None, description="自动备份触发时间 HH:MM")
    auto_backup_keep: int | None = Field(default=None, description="自动备份保留份数")


class ReportDefaultsView(ApiModel):
    requirements: str = Field(description="内置报告通用写作要求")
    week_template: str = Field(description="内置周报模板")
    month_template: str = Field(description="内置月报模板")
    year_template: str = Field(description="内置年终总结模板")


def defaults() -> WorkspaceSettingsView:
    return WorkspaceSettingsView(
        collapse_shortcut=DEFAULT_COLLAPSE,
        quick_todo_shortcut=DEFAULT_QUICK_TODO,
        search_shortcut=DEFAULT_SEARCH,
        prev_nav_shortcut=DEFAULT_PREV_NAV,
        next_nav_shortcut=DEFAULT_NEXT_NAV,
        ai_base_url="",
        ai_model="",
        ai_api_key="",
        ai_models=[],
        current_model_id="",
        ai_feature_models={},
        report_owner_name="",
        report_group_name="",
        report_requirements=REQUIREMENTS,
        week_template=WEEK_TEMPLATE,
        month_template=MONTH_TEMPLATE,
        year_template=YEAR_TEMPLATE,
        auto_weekly_enabled=False,
        auto_weekly_day=5,
        auto_weekly_time=DEFAULT_TIME,
        auto_weekly_todo="",
        auto_monthly_enabled=False,
        auto_monthly_day=0,
        auto_monthly_time=DEFAULT_TIME,
        auto_monthly_todo="",
        auto_yearly_enabled=False,
        auto_yearly_month=12,
        auto_yearly_day=31,
        auto_yearly_time=DEFAULT_TIME,
        auto_yearly_todo="",
        auto_backup_enabled=False,
        auto_backup_time=DEFAULT_BACKUP_TIME,
        auto_backup_keep=DEFAULT_BACKUP_KEEP,
    )


def report_defaults() -> ReportDefaultsView:
    return ReportDefaultsView(
        requirements=REQUIREMENTS,
        week_template=WEEK_TEMPLATE,
        month_template=MONTH_TEMPLATE,
        year_template=YEAR_TEMPLATE,
    )


class AiTestRequest(ApiModel):
    base_url: str = Field(description="OpenAI 兼容接口 Base URL")
    model: str = Field(description="模型名称")
    api_key: str = Field(description="API Key")


class AiTestResult(ApiModel):
    ok: bool = Field(description="连通性测试是否成功")
    model: str = Field(description="实际使用的模型名称")
    latency_ms: int = Field(description="请求耗时（毫秒）")
    reply: str = Field(description="模型返回的测试回复")
