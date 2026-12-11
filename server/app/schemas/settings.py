"""按用户的工作台设置：快捷键、AI 接口、报告模板与自动生成时间。

默认值和归一化规则与插件 SettingsService 一致。
"""

from app.schemas.common import ApiModel
from app.services.report_defaults import (
    MONTH_TEMPLATE,
    REQUIREMENTS,
    WEEK_TEMPLATE,
    YEAR_TEMPLATE,
)

DEFAULT_COLLAPSE = "z+d+v"
DEFAULT_QUICK_TODO = "n+t"
DEFAULT_SEARCH = "s+s"
DEFAULT_TIME = "18:00"


class WorkspaceSettingsView(ApiModel):
    collapse_shortcut: str
    quick_todo_shortcut: str
    search_shortcut: str
    ai_base_url: str
    ai_model: str
    ai_api_key: str
    report_owner_name: str
    report_group_name: str
    report_requirements: str
    week_template: str
    month_template: str
    year_template: str
    auto_weekly_enabled: bool
    auto_weekly_day: int
    auto_weekly_time: str
    auto_weekly_todo: str
    auto_monthly_enabled: bool
    auto_monthly_day: int
    auto_monthly_time: str
    auto_monthly_todo: str
    auto_yearly_enabled: bool
    auto_yearly_month: int
    auto_yearly_day: int
    auto_yearly_time: str
    auto_yearly_todo: str


class WorkspaceSettingsRequest(ApiModel):
    collapse_shortcut: str | None = None
    quick_todo_shortcut: str | None = None
    search_shortcut: str | None = None
    ai_base_url: str | None = None
    ai_model: str | None = None
    ai_api_key: str | None = None
    report_owner_name: str | None = None
    report_group_name: str | None = None
    report_requirements: str | None = None
    week_template: str | None = None
    month_template: str | None = None
    year_template: str | None = None
    auto_weekly_enabled: bool | None = None
    auto_weekly_day: int | None = None
    auto_weekly_time: str | None = None
    auto_weekly_todo: str | None = None
    auto_monthly_enabled: bool | None = None
    auto_monthly_day: int | None = None
    auto_monthly_time: str | None = None
    auto_monthly_todo: str | None = None
    auto_yearly_enabled: bool | None = None
    auto_yearly_month: int | None = None
    auto_yearly_day: int | None = None
    auto_yearly_time: str | None = None
    auto_yearly_todo: str | None = None


class ReportDefaultsView(ApiModel):
    requirements: str
    week_template: str
    month_template: str
    year_template: str


def defaults() -> WorkspaceSettingsView:
    return WorkspaceSettingsView(
        collapse_shortcut=DEFAULT_COLLAPSE,
        quick_todo_shortcut=DEFAULT_QUICK_TODO,
        search_shortcut=DEFAULT_SEARCH,
        ai_base_url="",
        ai_model="",
        ai_api_key="",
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
    )


def report_defaults() -> ReportDefaultsView:
    return ReportDefaultsView(
        requirements=REQUIREMENTS,
        week_template=WEEK_TEMPLATE,
        month_template=MONTH_TEMPLATE,
        year_template=YEAR_TEMPLATE,
    )
