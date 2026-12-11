"""AI 报告生成。

素材口径与插件一致：归档 / 不参与汇报的项目整体排除，历史报告不作为素材，
新增按创建时间、完成按完成时间、不用处理按标记时间统计。
HTTP 生成不落库，前端拿到内容后自己保存；只有定时任务会写文档。
"""

import re
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import ApiError
from app.config import get_settings
from app.db import parse_iso_datetime
from app.models.git_history import ProjectGitHistory
from app.models.note import Note
from app.models.project import Project
from app.models.todo import Todo
from app.schemas.search import ReportResponse
from app.services import settings as settings_service
from app.services.ai import AiClient
from app.services.report_defaults import (
    MONTH_TEMPLATE,
    REQUIREMENTS,
    WEEK_TEMPLATE,
    YEAR_TEMPLATE,
)
from app.services.status import normalize_status, status_of

MAX_PERIOD_DAYS = 366
MAX_RECENT_NOTES = 2
REPORT_TITLE = (
    r"^(?:\d{4} 年 \d{1,2} 月工作月报|\d{4}-\d{2}-\d{2} ~ \d{4}-\d{2}-\d{2} 工作周报"
    r"|\d{4} 年终总结|\d{4} 年终述职|\d{4} 年工作年报|\d{4} 年 \d{1,2} 月工作回顾"
    r"|\d{4}-\d{2}-\d{2} ~ \d{4}-\d{2}-\d{2} 工作回顾)$"
)

BASE_SYSTEM_PROMPT = """你是软件研发团队的工作汇报助手。请根据用户提供的真实工作数据，写一份可以直接发给直属上级或项目群的中文周报 / 月报 / 年终总结正文。
必须遵守的规则：
1. 只使用提供的数据和基于数据的合理推断。不要虚构项目、数字、人名或确定日期；推断不出具体日期、验收标准时写「待确认」，不要用空话填充。
2. 严格按 <requirements> 中的通用写作要求和 <template> 中的结构输出；两者都只是写作指导，不要原样输出说明文字。
3. 周报使用「本周 / 下周」，月报使用「本月 / 下月」，年终总结使用「本年 / 明年」；模板标题里的时间词要按当前周期替换。正文不要输出一级标题，也不要使用代码围栏。
4. Markdown 表格最多 6 列，列数以模板为准；只有模板明确允许多行的单元格才用 <br> 分行，其余单元格保持单行。
5. 按项目组织：只写本周期有动态的活跃项目，没有动态的项目不写；没有跨项目共性时不要合并成空泛总结。
6. 动笔前先通读全部素材：项目当前阶段与阶段变更、项目说明、本周期新增 / 完成 / 不用处理 / 未完成待办及其详情、本周期文档与近期文档的标题和摘要。
7. 结果导向，写结果不写过程：每条包含动作、产出、结果或数据变化，项目写清从什么状态到什么状态；禁止流水账、形容词堆砌、只写「做了 / 推进了」。
8. 进度优先使用数据里的「待办完成率」，写成「进度：XX%」；数据里没有就写「进度：待确认」，不要编造百分比。
9. 全文控制在一分钟内能读完：领导只关心进展、风险、需要支持和下一步；本周期没有结果时写进度和阶段产出，不虚构结果。
10. 若数据里给了「报告抬头」，正文第一行原样输出该抬头，再空一行开始第一节；没有就不输出。
11. 模板没有要求的章节不要自行增加；模板标注「可省略」的章节没有内容时，按模板说明省略或只保留标题。"""

STATUS_LABELS = {
    "NOT_STARTED": "未开始",
    "DEV": "开发中",
    "TEST": "测试中",
    "RELEASED": "已上线",
    "MAINTENANCE": "维护中",
    "ARCHIVED": "已归档",
}


def _parse_date(value: str, label: str) -> date:
    try:
        return date.fromisoformat((value or "").strip())
    except ValueError as error:
        raise ApiError.bad_request(f"{label}格式应为 YYYY-MM-DD") from error


def title_of(view: str, start: date, end: date) -> str:
    if view == "year":
        return f"{start.year} 年终总结"
    if view == "month":
        return f"{start.year} 年 {start.month} 月工作月报"
    return f"{start} ~ {end} 工作周报"


def _in_period(value: date | None, start: date, end: date) -> bool:
    return value is not None and start <= value <= end


def _created_date(todo: Todo) -> date | None:
    return todo.created_at.date() if todo.created_at else None


def _date_of(value: datetime | None) -> date | None:
    return value.date() if value else None


def _project_rank(status: str) -> int:
    return {
        "ARCHIVED": 0,
        "NOT_STARTED": 1,
        "DEV": 2,
        "TEST": 3,
        "RELEASED": 4,
        "MAINTENANCE": 5,
    }.get(status, 0)


def _is_report_title(title: str) -> bool:
    return bool(re.fullmatch(REPORT_TITLE, (title or "").strip()))


def _brief(text: str | None, limit: int = 200) -> str:
    value = " ".join((text or "").split())
    return value[:limit]


def _commit_date(commit: dict) -> date | None:
    parsed = parse_iso_datetime(str(commit.get("authoredAt") or ""))
    return parsed.date() if parsed else None


def _commit_line(commit: dict) -> str:
    day = _commit_date(commit)
    author = str(commit.get("author") or "").strip()
    subject = _brief(str(commit.get("subject") or ""), 160)
    parts = [day.isoformat() if day else "", author, subject]
    return "- " + " ".join(part for part in parts if part)


def _todo_line(todo: Todo) -> str:
    parts = [todo.title]
    if todo.detail:
        parts.append(f"详情：{_brief(todo.detail, 300)}")
    if todo.due_date:
        parts.append(f"截止 {todo.due_date}")
    parts.append(f"优先级 {todo.priority}")
    if todo.reporter:
        parts.append(f"提出人 {todo.reporter}")
    return "- " + "；".join(parts)


def build_prompt(
    view: str,
    start: date,
    end: date,
    reporter: str,
    header: str,
    todos: list[Todo],
    projects: list[Project],
    notes: list[Note],
    git_histories: list[ProjectGitHistory],
) -> str:
    archived = {
        project.name
        for project in projects
        if status_of(project) == "ARCHIVED" or project.report_excluded
    }
    active_projects = [project for project in projects if project.name not in archived]
    titles = {project.name: project.title for project in active_projects}
    report_todos = [
        todo for todo in todos if todo.project is None or todo.project not in archived
    ]
    source_notes = [
        note
        for note in notes
        if not _is_report_title(note.title)
        and (note.project is None or note.project not in archived)
    ]

    created = [t for t in report_todos if _in_period(_created_date(t), start, end)]
    completed = [t for t in report_todos if _in_period(_date_of(t.completed_at), start, end)]
    dismissed = [
        t
        for t in report_todos
        if t.dismissed and _in_period(_date_of(t.dismissed_at) or _created_date(t), start, end)
    ]
    open_todos = [t for t in report_todos if not t.completed and not t.dismissed]
    today = date.today()
    stale = [
        t for t in open_todos if _created_date(t) and _created_date(t) < today - timedelta(days=7)
    ]
    overdue = [
        t
        for t in open_todos
        if t.due_date and date.fromisoformat(t.due_date) < today
    ]
    high_open = [t for t in open_todos if t.priority == "HIGH"]

    active_notes = [n for n in source_notes if _in_period(n.updated_at.date(), start, end)]

    git_by_project: dict[str, list[dict]] = {}
    for row in git_histories:
        if row.project not in titles:
            continue
        commits = [
            commit
            for commit in (row.commits or [])
            if isinstance(commit, dict) and _in_period(_commit_date(commit), start, end)
        ]
        if commits:
            git_by_project[row.project] = sorted(
                commits, key=lambda commit: _commit_date(commit) or date.min, reverse=True
            )
    git_count = sum(len(items) for items in git_by_project.values())

    def group(items: list[Todo]) -> dict[str, list[Todo]]:
        result: dict[str, list[Todo]] = {}
        for todo in items:
            key = todo.project if todo.project in titles else ""
            result.setdefault(key, []).append(todo)
        return result

    created_group = group(created)
    completed_group = group(completed)
    dismissed_group = group(dismissed)
    open_group = group(open_todos)

    lines: list[str] = []
    if header:
        lines.append(f"报告抬头：{header}")
    view_label = {"year": "年报", "month": "月报"}.get(view, "周报")
    lines.append(
        f"统计周期：{start} 至 {end}（{view_label}，共 {(end - start).days + 1} 天）"
    )
    lines.append(f"生成日期：{today}")
    lines.append(f"报告人：{reporter}")
    lines.append("统计口径：新增按创建时间；完成按完成时间；不用处理按标记时间（缺失时按创建时间）。")
    lines.append(
        f"数据规模：待办 {len(report_todos)} 条，活跃项目 {len(active_projects)} 个，"
        f"文档 {len(active_notes)} 篇，代码提交 {git_count} 次。"
    )
    lines.append("")
    lines.append("一、按项目的周期动态")

    ordered = sorted(
        active_projects,
        key=lambda project: (
            1 if _project_rank(status_of(project)) >= 5 else 0,
            -_project_rank(status_of(project)),
        ),
    )
    for index, project in enumerate(ordered, start=1):
        done = sum(
            1 for todo in report_todos if todo.project == project.name and todo.completed
        )
        opened = sum(
            1
            for todo in report_todos
            if todo.project == project.name and not todo.completed and not todo.dismissed
        )
        progress = (
            f"{round(done * 100 / (done + opened))}%（完成 {done} / 未完成 {opened}）"
            if done + opened
            else "待确认"
        )
        lines.append(f"### 项目 {index}：{project.title}")
        lines.append(f"- 当前状态：{STATUS_LABELS.get(status_of(project), status_of(project))}")
        if project.modules:
            lines.append(f"- 标签：{'、'.join(project.modules)}")
        if project.note:
            lines.append(f"- 项目说明：{_brief(project.note, 300)}")
        changes = [
            item
            for item in (project.status_history or [])
            if isinstance(item, dict) and item.get("startedAt")
        ]
        if changes:
            rendered = []
            for item in changes:
                parsed = parse_iso_datetime(str(item.get("startedAt")))
                if parsed and _in_period(parsed.date(), start, end):
                    rendered.append(
                        f"{STATUS_LABELS.get(normalize_status(item.get('status')), item.get('status'))}"
                        f"（{parsed.date()}）"
                    )
            if rendered:
                lines.append(f"- 本周期阶段变更：{' → '.join(rendered)}")
        lines.append(f"- 待办完成率：{progress}")
        for label, group_items in (
            ("本周期新增", created_group.get(project.name, [])),
            ("本周期完成", completed_group.get(project.name, [])),
            ("本周期不用处理", dismissed_group.get(project.name, [])),
            ("当前未完成", open_group.get(project.name, [])),
        ):
            if not group_items:
                continue
            lines.append(f"- {label}（{len(group_items)}）：")
            lines.extend(
                "  " + _todo_line(todo) for todo in group_items[:15]
            )
        project_notes = [n for n in active_notes if n.project == project.name]
        if project_notes:
            lines.append("- 本周期文档：")
            for note in project_notes[:10]:
                summary = _brief(note.summary or "", 200)
                lines.append(f"  - {note.title}" + (f"：{summary}" if summary else ""))
        recent = sorted(
            [n for n in source_notes if n.project == project.name and n not in project_notes],
            key=lambda note: note.updated_at,
            reverse=True,
        )[:MAX_RECENT_NOTES]
        if recent:
            lines.append("- 近期文档：")
            for note in recent:
                summary = _brief(note.summary or "", 160)
                lines.append(f"  - {note.title}" + (f"：{summary}" if summary else ""))
        project_commits = git_by_project.get(project.name, [])
        if project_commits:
            limit = 40 if view == "year" else 20
            lines.append(f"- 本周期代码提交（{len(project_commits)}）：")
            lines.extend("  " + _commit_line(commit) for commit in project_commits[:limit])
        lines.append("")

    unclassified = (
        created_group.get("", [])
        + completed_group.get("", [])
        + open_group.get("", [])
    )
    if unclassified:
        lines.append("### 未分类待办")
        lines.extend(_todo_line(todo) for todo in unclassified[:20])
        lines.append("")

    lines.append("二、整体情况")
    lines.append(f"- 本周期新增 {len(created)} 条，完成 {len(completed)} 条，不用处理 {len(dismissed)} 条。")
    lines.append(f"- 当前未完成 {len(open_todos)} 条，其中超过 7 天未完成 {len(stale)} 条，已逾期 {len(overdue)} 条，高优先级 {len(high_open)} 条。")
    if overdue:
        lines.append("- 逾期待办：")
        lines.extend(_todo_line(todo) for todo in overdue[:10])

    return "\n".join(lines)


def system_prompt(requirements: str, template: str) -> str:
    return (
        BASE_SYSTEM_PROMPT
        + "\n<requirements>\n"
        + (requirements or REQUIREMENTS)
        + "\n</requirements>\n<template>\n"
        + template
        + "\n</template>"
    )


def _template_for(view: str, week: str, month: str, year: str) -> str:
    if view == "year":
        return year or YEAR_TEMPLATE
    if view == "month":
        return month or MONTH_TEMPLATE
    return week or WEEK_TEMPLATE


def _clean_output(raw: str) -> str:
    body = (raw or "").strip()
    if body.startswith("```"):
        newline = body.find("\n")
        if newline >= 0:
            body = body[newline + 1 :].strip()
        if body.endswith("```"):
            body = body[:-3].strip()
    if body.startswith("# "):
        newline = body.find("\n")
        body = body[newline + 1 :].strip() if newline >= 0 else ""
    if not body:
        raise ApiError(502, "AI_BAD_OUTPUT", "AI 返回内容为空，请重试")
    return body


async def _report_todo_name(
    session: AsyncSession, owner: str, view: str, preferred: str = ""
) -> str:
    """优先用设置里选定的待办；它被删除或不属于当前用户时退回同名匹配。"""
    name = (preferred or "").strip()
    if name:
        todo = await session.scalar(
            select(Todo).where(Todo.owner == owner, Todo.name == name)
        )
        if todo is not None:
            return todo.name
    candidates = {
        "month": ("写月报", "月报"),
        "year": ("年终总结", "写年终总结", "年终述职"),
    }.get(view, ("写周报", "周报"))
    todo = await session.scalar(
        select(Todo).where(Todo.owner == owner, Todo.title.in_(candidates)).limit(1)
    )
    return todo.name if todo else ""


async def generate(
    session: AsyncSession, owner: str, view: str, start_text: str, end_text: str
) -> ReportResponse:
    view = (view or "").strip()
    if view not in {"month", "week", "year"}:
        raise ApiError.bad_request("view 只能是 month、week 或 year")
    start = _parse_date(start_text, "开始日期")
    end = _parse_date(end_text, "结束日期")
    if end < start:
        raise ApiError.bad_request("结束日期不能早于开始日期")
    if (end - start).days > MAX_PERIOD_DAYS:
        raise ApiError.bad_request("统计周期不能超过一年")

    settings = await settings_service.get_settings(session, owner)
    reporter = settings.report_owner_name or owner

    todos = list(
        await session.scalars(
            select(Todo).where(Todo.owner == owner).order_by(Todo.created_at.desc())
        )
    )
    projects = list(
        await session.scalars(
            select(Project).where(Project.owner == owner).order_by(Project.created_at.asc())
        )
    )
    notes = list(
        await session.scalars(
            select(Note).where(Note.owner == owner).order_by(Note.updated_at.desc())
        )
    )
    git_histories = list(
        await session.scalars(
            select(ProjectGitHistory).where(ProjectGitHistory.owner == owner)
        )
    )

    header = _header(settings.report_group_name, view, start, end)
    prompt = build_prompt(
        view, start, end, reporter, header, todos, projects, notes, git_histories
    )
    client = AiClient.from_settings_row(settings.model_dump(), get_settings())
    content = await client.chat(
        [
            {
                "role": "system",
                "content": system_prompt(
                    settings.report_requirements,
                    _template_for(
                        view,
                        settings.week_template,
                        settings.month_template,
                        settings.year_template,
                    ),
                ),
            },
            {"role": "user", "content": prompt},
        ]
    )
    return ReportResponse(
        title=title_of(view, start, end),
        content=_clean_output(content),
        todo=await _report_todo_name(
            session,
            owner,
            view,
            {
                "week": settings.auto_weekly_todo,
                "month": settings.auto_monthly_todo,
                "year": settings.auto_yearly_todo,
            }.get(view, ""),
        ),
    )


def _header(group: str, view: str, start: date, end: date) -> str:
    name = (group or "").strip()
    if not name:
        return ""
    if view == "year":
        return f"{name}{start.year}年终总结"
    if view == "month":
        return f"{name}{start.year}年{start.month}月"
    return f"{name}{start.month:02d}{start.day:02d}{end.month:02d}{end.day:02d}"
