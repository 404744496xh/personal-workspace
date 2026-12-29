"""AI 报告生成。

素材口径：归档 / 未打「工作」标签的项目整体排除，历史报告不作为素材，
但会取上一期报告的「下期计划」作为对照与承接依据；学习笔记不进入工作素材。
新增按创建时间、完成按完成时间、不用处理按标记时间统计。
HTTP 生成不落库，前端拿到内容后自己保存；只有定时任务会写文档。
"""

import re
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ai import AiClient
from app.core.config import get_settings
from app.core.db import parse_iso_datetime
from app.core.errors import ApiError
from app.modules.auth.models import User
from app.modules.notes.models import Note
from app.modules.projects.models import Project, ProjectGitHistory
from app.modules.projects.service import REPORT_PROJECT_TAG
from app.modules.projects.status import normalize_status, status_of
from app.modules.reports.defaults import (
    MONTH_TEMPLATE,
    REQUIREMENTS,
    WEEK_TEMPLATE,
    YEAR_TEMPLATE,
)
from app.modules.reports.schemas import ReportResponse
from app.modules.settings import service as settings_service
from app.modules.todos.models import Todo
from app.shared.text import excerpt_of

MAX_PERIOD_DAYS = 366
MAX_RECENT_NOTES = 2
MAX_PROJECT_ENVIRONMENTS = 6
MAX_PROJECT_NOTE = 240
MAX_NOTE_EXCERPT = 500
MAX_RECENT_NOTE_EXCERPT = 240
MAX_DETAIL_CHARS = 200
MAX_PROJECT_TODOS = 15
MAX_OPEN_ITEMS = 12
MAX_PREVIOUS_PLAN_CHARS = 2000
PLAN_HEADING = re.compile(r"^(#{1,6})\s*(.+?)\s*$")
REPORT_TITLE = (
    r"^(?:\d{4} 年 \d{1,2} 月工作月报|\d{4}-\d{2}-\d{2} ~ \d{4}-\d{2}-\d{2} 工作周报"
    r"|\d{4} 年终总结|\d{4} 年终述职|\d{4} 年工作年报|\d{4} 年 \d{1,2} 月工作回顾"
    r"|\d{4}-\d{2}-\d{2} ~ \d{4}-\d{2}-\d{2} 工作回顾)$"
)
# 写周报、年终总结这类“汇报本身”的事务性待办不进报告素材
REPORT_META_TITLE = re.compile(
    r"^(?:写|做|填|交|提交|上报|发|整理|汇总|完成|准备|更新|本周|下周|本月|下月|年度|年终|月度)*"
    r"(?:工作)?(?:周报|月报|年报|年终总结|年度总结|月度总结|工作总结|年终述职|述职报告|工作汇报|汇报材料)"
    r"(?:上报|提交|整理|初稿|定稿|材料|汇报|工作)*$"
)

BASE_SYSTEM_PROMPT = """你是软件研发团队的工作汇报助手。请根据用户提供的真实工作数据，写一份可以直接发给上级领导的中文周报 / 月报 / 年终总结正文。
必须遵守的规则：
1. 只使用提供的数据和基于数据的合理推断。不要虚构项目、数字、人名或确定日期；推断不出具体日期、验收标准时写「待确认」，不要用空话填充。
2. 严格按 <requirements> 中的通用写作要求和 <template> 中的结构输出；两者都只是写作指导，不要原样输出说明文字。
3. 周报使用「本周 / 下周」，月报使用「本月 / 下月」，年终总结使用「本年 / 明年」；模板标题里的时间词要按当前周期替换。正文不要输出一级标题，也不要使用代码围栏。
4. Markdown 表格最多 6 列，列数以模板为准；只有模板明确允许多行的单元格才用 <br> 分行，其余单元格保持单行。
5. 按项目组织：只写本周期有动态的活跃项目，没有动态的项目不写；没有跨项目共性时不要合并成空泛总结。
6. 动笔前先通读全部素材，区分事实与过程：先提炼每个项目本周期的真实产出、结果和影响（目标是否达成、业务处于什么阶段、解决了或发现了什么问题），再按模板撰写；禁止把待办、需求或文档标题逐条翻译成周报。
7. 面向直属上级写：结论先行，每条用「对象 + 动作 + 结果/影响」表达（完成了什么、带来什么业务结果或推进到哪个阶段）；禁止流水账、形容词堆砌和没有对象的空泛套话（如「持续推进」「持续跟进」「全面赋能」），每条都要让上级能判断结果和影响。
8. 完成事项按业务能力归并，只写到业务方向级的阶段结论（如「围绕考试调研、线上培训等核心业务完成一轮迭代优化，核心链路运行平稳」），不逐项罗列完成的功能点、子功能、子模块或实现细节（如导出、提醒、统计、催办等），不在业务方向后续写具体功能名，不用顿号堆砌多项明细；禁止把待办清单改写成功能清单，同一句最多点出 1-2 个业务方向。
9. 周报不写具体统计数字：不写待办 / 需求 / 文档 / 代码提交数量、完成率、进度百分比等数字，也不用「等 N 项」这类计数写法（日期、时间节点及模板明确要求的数据除外）；月报和年终总结只在模板明确要求时写必要数据，不堆砌数字，任何报告都不得编造数据。
10. 用业务语言，不写底层细节：不写报错码、框架 / 组件名、字段名、类名、接口路径、排查过程等实现细节；遇到技术问题，转换成对业务 / 用户的影响、影响范围和应对措施。
11. 计划、实际、状态与下周计划必须前后一致：实际要回应计划；未完成的计划要写明差距和原因，不能写成已完成，也不得标「绿」；有未解决风险或阻塞时状态不能标绿。
12. 风险与阻塞必须如实上报：素材里有风险、阻塞、逾期、依赖未满足或需协调事项时，必须写入对应章节，不能省略或轻描淡写；按「现状（业务语言）—影响范围—已采取措施—下一步 / 需支持」写，已定位但未解决的事项不能写成已处置或已解决。
13. 下周计划要可验证：写清可检查的业务结果 / 交付物和验收标准，避免「继续推进」「持续跟进」等无法对齐预期的模糊表述；优先承接本周未完成事项和下一里程碑。
14. 全文控制在一分钟内能读完：领导只关心目标达成、偏差、风险、需要支持和下一步；本周期没有结果时写阶段产出和当前状态，不虚构结果。
15. 若数据里给了「报告抬头」，正文第一行原样输出该抬头，再空一行开始第一节；没有就不输出。
16. 模板没有要求的章节不要自行增加；模板标注「可省略」的章节没有内容时，按模板说明省略或只保留标题；省略某节后其余章节序号顺延，不要跳号。
17. 素材给了「上一期报告中的下期计划」时，写「计划与实际」要对照它，下期计划优先承接其中未完成项；不要整段照抄旧报告正文。"""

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


def _local_date(value: datetime | None) -> date | None:
    """按服务器本地时区取日期；入库时间是 UTC，跨零点不能直接取 .date()。"""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone().date()


def _created_date(todo: Todo) -> date | None:
    return _local_date(todo.created_at)


def _date_of(value: datetime | None) -> date | None:
    return _local_date(value)


def _project_rank(status: str) -> int:
    """和插件一致：维护中排最前，已归档排最后。"""
    return {
        "NOT_STARTED": 0,
        "DEV": 1,
        "TEST": 2,
        "RELEASED": 3,
        "MAINTENANCE": 4,
        "ARCHIVED": 5,
    }.get(status, 1)


def _is_report_title(title: str) -> bool:
    return bool(re.fullmatch(REPORT_TITLE, (title or "").strip()))


def _is_report_meta_title(text: str, project_titles: list[str] | tuple[str, ...] = ()) -> bool:
    value = " ".join((text or "").split())
    value = re.sub(r"^\d+[、.．]\s*", "", value)
    for title in sorted({t for t in project_titles if t}, key=len, reverse=True):
        if value.startswith(title):
            rest = value[len(title) :].lstrip()
            if rest and rest[0] in "-—–:：·/":
                value = rest[1:].strip()
            break
    value = re.sub(r"[\s*`~：:]+", "", value)
    return bool(REPORT_META_TITLE.fullmatch(value))


def _filter_previous_plan(text: str, project_titles: list[str] | tuple[str, ...]) -> str:
    """去掉上一期计划里“写周报 / 年终总结”这类事务行，避免被继续承接。"""
    if not text:
        return ""
    kept: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if cells and _is_report_meta_title(cells[0], project_titles):
                continue
        elif stripped.startswith(("-", "*", "+")):
            if _is_report_meta_title(stripped.lstrip("-*+ "), project_titles):
                continue
        kept.append(line.rstrip())
    return "\n".join(kept).strip()


def _has_status_change(project: Project, start: date, end: date) -> bool:
    for item in project.status_history or []:
        if not isinstance(item, dict) or not item.get("startedAt"):
            continue
        parsed = parse_iso_datetime(str(item.get("startedAt")))
        if parsed and _in_period(_local_date(parsed), start, end):
            return True
    return False


def _previous_report_titles(view: str, start: date) -> list[str]:
    if view == "week":
        previous_end = start - timedelta(days=1)
        previous_start = start - timedelta(days=7)
        return [
            f"{previous_start} ~ {previous_end} 工作周报",
            f"{previous_start} ~ {previous_end} 工作回顾",
        ]
    if view == "month":
        current_first = start.replace(day=1)
        previous_end = current_first - timedelta(days=1)
        previous_start = previous_end.replace(day=1)
        return [
            f"{previous_start.year} 年 {previous_start.month} 月工作月报",
            f"{previous_start.year} 年 {previous_start.month} 月工作回顾",
        ]
    return []


def _extract_plan(content: str, keywords: tuple[str, ...]) -> str:
    """只抽取上一期报告里的下期计划章节，避免把整篇旧报告塞进提示词。"""
    lines = (content or "").splitlines()
    captured: list[str] = []
    level = 0
    active = False
    for line in lines:
        stripped = line.strip()
        match = PLAN_HEADING.match(stripped)
        if match:
            heading_level = len(match.group(1))
            title = match.group(2)
            if not active and any(keyword in title for keyword in keywords):
                active = True
                level = heading_level
                captured.append(stripped)
                continue
            if active and heading_level <= level:
                break
        if active:
            captured.append(line.rstrip())
    text = "\n".join(captured).strip()
    if len(text) > MAX_PREVIOUS_PLAN_CHARS:
        text = text[:MAX_PREVIOUS_PLAN_CHARS].rstrip() + "\n…（已截断）"
    return text


async def _previous_report_plan(
    session: AsyncSession, owner: str, view: str, start: date
) -> str:
    titles = _previous_report_titles(view, start)
    if not titles:
        return ""
    note = await session.scalar(
        select(Note)
        .where(
            Note.owner == owner,
            Note.title.in_(titles),
        )
        .order_by(Note.updated_at.desc())
        .limit(1)
    )
    if note is None:
        return ""
    return _extract_plan(note.content or "", ("下周工作计划", "下周计划", "下月工作计划", "下月计划"))


def _brief(text: str | None, limit: int = 200) -> str:
    value = " ".join((text or "").split())
    return value[:limit]


def _commit_date(commit: dict) -> date | None:
    """只接受带时区偏移的时间；和插件一致，无偏移提交不进周期统计。"""
    raw = str(commit.get("authoredAt") or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return _local_date(parsed)


def _commit_line(commit: dict) -> str:
    day = _commit_date(commit)
    author = str(commit.get("author") or "").strip()
    subject = _brief(str(commit.get("subject") or ""), 160)
    parts = [day.isoformat() if day else "", author, subject]
    return "- " + " ".join(part for part in parts if part)


def _todo_line(
    todo: Todo, project_titles: dict[str, str], detailed: bool = False
) -> str:
    """周报/月报只给标题，避免模型把待办元数据原样抄进报告；年报保留细节供复盘。"""
    where: list[str] = []
    if todo.project:
        where.append(project_titles.get(todo.project, "未分类"))
        if todo.module:
            where.append(todo.module)
    else:
        where.append("未分类")
    line = f"- [{' / '.join(where)}] {todo.title}"
    if not detailed:
        return line
    extras: list[str] = []
    if todo.priority == "HIGH":
        extras.append("高优先级")
    if todo.reporter:
        extras.append(f"提出人 {todo.reporter}")
    if todo.due_date:
        extras.append(f"截止 {todo.due_date}")
    if todo.detail:
        extras.append(f"详情：{_brief(todo.detail, MAX_DETAIL_CHARS)}")
    if extras:
        line += f"（{'；'.join(extras)}）"
    return line


def _append_todo_list(
    lines: list[str],
    label: str,
    todos: list[Todo],
    project_titles: dict[str, str],
    limit: int,
    detailed: bool,
) -> None:
    if not todos:
        return
    lines.append(f"   {label}（{len(todos)}）：")
    for todo in todos[:limit]:
        lines.append("     " + _todo_line(todo, project_titles, detailed))
    if len(todos) > limit:
        lines.append(f"     - 其余 {len(todos) - limit} 条已省略")


def _append_note_list(
    lines: list[str], label: str, notes: list[Note], max_excerpt: int
) -> None:
    if not notes:
        return
    lines.append(f"   {label}：")
    for note in notes:
        extras: list[str] = []
        if note.module:
            extras.append(note.module)
        if note.tags:
            extras.append("标记：" + "、".join(note.tags))
        if note.todos:
            extras.append(f"关联待办 {len(note.todos)} 条")
        if note.updated_at:
            extras.append(f"更新于 {_local_date(note.updated_at)}")
        line = f"   - 《{note.title}》"
        if extras:
            line += f"（{'；'.join(extras)}）"
        lines.append(line)
        excerpt = excerpt_of(note.content or "")
        if excerpt:
            lines.append(f"     摘要：{_brief(excerpt, max_excerpt)}")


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
    previous_plan: str = "",
    excluded_todo_names: set[str] | frozenset[str] = frozenset(),
) -> str:
    excluded = {
        project.name
        for project in projects
        if status_of(project) == "ARCHIVED"
        or REPORT_PROJECT_TAG not in (project.tags or [])
    }
    active_projects = [project for project in projects if project.name not in excluded]
    project_titles = [project.title for project in projects]
    report_todos: list[Todo] = []
    meta_todo_projects: set[str] = set()
    for todo in todos:
        if todo.project is not None and todo.project in excluded:
            continue
        if todo.name in excluded_todo_names or _is_report_meta_title(
            todo.title, project_titles
        ):
            if todo.project:
                meta_todo_projects.add(todo.project)
            continue
        report_todos.append(todo)
    source_notes = [
        note
        for note in notes
        if not _is_report_title(note.title)
        and (note.project is None or note.project not in excluded)
    ]
    if previous_plan:
        previous_plan = _filter_previous_plan(previous_plan, project_titles)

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

    active_notes = [
        n for n in source_notes if _in_period(_local_date(n.updated_at), start, end)
    ]
    active_names = {project.name for project in active_projects}

    # 一个项目可能有多个仓库：合并各自的提交，按 (仓库, hash) 去重后统一倒序
    git_buckets: dict[str, dict[tuple[str, str], dict]] = {}
    for row in git_histories:
        if row.project not in active_names:
            continue
        bucket = git_buckets.setdefault(row.project, {})
        for commit in row.commits or []:
            if not isinstance(commit, dict):
                continue
            if not _in_period(_commit_date(commit), start, end):
                continue
            key = (row.repo or "", str(commit.get("hash") or ""))
            bucket[key] = commit
    git_by_project: dict[str, list[dict]] = {
        project: sorted(
            commits.values(),
            key=lambda commit: _commit_date(commit) or date.min,
            reverse=True,
        )
        for project, commits in git_buckets.items()
        if commits
    }
    git_count = sum(len(items) for items in git_by_project.values())

    # 整个项目只剩“写周报 / 年终总结”这类待办、又没有文档或提交时，不把项目带进报告
    projects_with_todos = {todo.project for todo in report_todos if todo.project}
    projects_with_notes = {note.project for note in source_notes if note.project}
    meta_only_projects = {
        project.name
        for project in active_projects
        if project.name in meta_todo_projects
        and project.name not in projects_with_todos
        and project.name not in projects_with_notes
        and project.name not in git_by_project
        and not _has_status_change(project, start, end)
    }
    active_projects = [
        project for project in active_projects if project.name not in meta_only_projects
    ]
    titles = {project.name: project.title for project in active_projects}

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
    if previous_plan:
        lines.append("")
        lines.append(
            "上一期报告中的下期计划（用于对照本期计划与实际、承接未完成事项，不要照抄旧内容）："
        )
        lines.append(previous_plan)
    lines.append("")
    lines.append("一、按项目的周期动态")

    ordered = sorted(
        active_projects,
        key=lambda project: (
            1 if _project_rank(status_of(project)) >= 5 else 0,
            -_project_rank(status_of(project)),
        ),
    )
    detailed = view == "year"

    def status_changes(project: Project) -> list[str]:
        rendered: list[str] = []
        for item in project.status_history or []:
            if not isinstance(item, dict) or not item.get("startedAt"):
                continue
            parsed = parse_iso_datetime(str(item.get("startedAt")))
            day = _local_date(parsed)
            if day and _in_period(day, start, end):
                label = STATUS_LABELS.get(
                    normalize_status(item.get("status")), str(item.get("status"))
                )
                rendered.append(f"{day} {label}")
        return rendered

    def render_project(index: int, project: Project) -> None:
        rank_status = STATUS_LABELS.get(status_of(project), status_of(project))
        line = (
            f"{index}. {project.title}｜{rank_status}"
            f"｜模块：{'、'.join(project.modules) if project.modules else '无'}"
            f"｜标签：{'、'.join(project.tags) if project.tags else '无'}"
        )
        done = sum(
            1 for todo in report_todos if todo.project == project.name and todo.completed
        )
        opened = sum(
            1
            for todo in report_todos
            if todo.project == project.name and not todo.completed and not todo.dismissed
        )
        # 没有待办的项目不输出完成率，避免模型写出「进度待确认」
        if done + opened:
            line += (
                f"｜待办完成率：{round(done * 100 / (done + opened))}%"
                f"（完成 {done} / 未完成 {opened}）"
            )
        environments = [
            f"{item.get('name')} {item.get('url')}".strip()
            for item in (project.environments or [])
            if isinstance(item, dict) and item.get("name") and item.get("url")
        ]
        if environments:
            line += f"｜环境：{'、'.join(environments[:MAX_PROJECT_ENVIRONMENTS])}"
            if len(environments) > MAX_PROJECT_ENVIRONMENTS:
                line += f" 等 {len(environments)} 个"
        if project.note:
            line += f"｜说明：{_brief(project.note, MAX_PROJECT_NOTE)}"
        changes = status_changes(project)
        if changes:
            line += f"｜本周期阶段变更：{'、'.join(changes)}"
        lines.append(line)
        render_period(project.name)

    def render_period(key: str) -> None:
        created_items = created_group.get(key, [])
        completed_items = completed_group.get(key, [])
        dismissed_items = dismissed_group.get(key, [])
        open_items = open_group.get(key, [])
        lines.append(
            f"   本周期：新增 {len(created_items)} 条、完成 {len(completed_items)} 条、"
            f"不用处理 {len(dismissed_items)} 条；当前未完成 {len(open_items)} 条。"
        )
        _append_todo_list(lines, "新增", created_items, titles, MAX_PROJECT_TODOS, detailed)
        _append_todo_list(
            lines, "完成", completed_items, titles, MAX_PROJECT_TODOS, detailed
        )
        _append_todo_list(
            lines, "不用处理", dismissed_items, titles, MAX_PROJECT_TODOS, detailed
        )
        _append_todo_list(
            lines, "当前未完成", open_items, titles, MAX_OPEN_ITEMS, detailed
        )
        period_notes = [n for n in active_notes if (n.project or "") == key]
        _append_note_list(lines, "本周期文档", period_notes[:10], MAX_NOTE_EXCERPT)
        recent = sorted(
            [
                n
                for n in source_notes
                if (n.project or "") == key and n not in period_notes
                and n not in active_notes
            ],
            key=lambda note: note.updated_at,
            reverse=True,
        )[:MAX_RECENT_NOTES]
        _append_note_list(lines, "近期文档（本周期外）", recent, MAX_RECENT_NOTE_EXCERPT)
        if key:
            project_commits = git_by_project.get(key, [])
            if project_commits:
                commit_limit = 40 if detailed else 20
                lines.append(
                    f"   本周期代码提交（{len(project_commits)}）："
                )
                lines.extend(
                    "   " + _commit_line(commit)
                    for commit in project_commits[:commit_limit]
                )
        lines.append("")

    for index, project in enumerate(ordered, start=1):
        render_project(index, project)

    unclassified_notes = [
        n for n in active_notes if not n.project or n.project not in titles
    ]
    has_unclassified = any(
        created_group.get("", [])
        or completed_group.get("", [])
        or dismissed_group.get("", [])
        or open_group.get("", [])
        or unclassified_notes
    )
    if has_unclassified:
        lines.append(f"{len(ordered) + 1}. 未分类")
        render_period("")

    lines.append("二、全局未完成与风险")
    lines.append(
        f"当前未完成 {len(open_todos)} 条，其中创建超过 7 天 {len(stale)} 条，"
        f"已逾期 {len(overdue)} 条，高优先级 {len(high_open)} 条。"
    )
    _append_todo_list(lines, "逾期待办", overdue, titles, 8, False)
    _append_todo_list(lines, "高优先级未完成", high_open, titles, 8, False)
    _append_todo_list(lines, "长期未完成", stale, titles, 8, False)

    lines.append("")
    lines.append(
        "请严格按系统提示中的模板撰写报告正文，不要复述数据清单；"
        "先提炼每个项目本周期的真实结果与影响，再按「对象 + 动作 + 结果/影响」表达，不要流水账或空泛套话；"
        "按项目和业务能力归并，不逐条罗列待办，不把完成的功能或需求逐项列出，只写业务方向级总结；"
        "周报面向领导，不写待办条数、需求数量、提交次数、完成率等具体数字（日期和时间节点除外），不写报错码或底层实现细节；"
        "有风险或阻塞必须写入风险章节，计划、实际、状态和下周计划保持一致，未完成计划或未解决风险不能标绿。"
    )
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
    # 循环待办完成后会生成同名下一条，优先匹配未完成的，避免反复关联旧条
    todo = await session.scalar(
        select(Todo)
        .where(
            Todo.owner == owner,
            Todo.title.in_(candidates),
            Todo.completed.is_(False),
            Todo.dismissed.is_(False),
        )
        .order_by(Todo.created_at.desc())
        .limit(1)
    )
    if todo is None:
        todo = await session.scalar(
            select(Todo)
            .where(Todo.owner == owner, Todo.title.in_(candidates))
            .order_by(Todo.created_at.desc())
            .limit(1)
        )
    return todo.name if todo else ""


async def generate(
    session: AsyncSession,
    owner: str,
    view: str,
    start_text: str,
    end_text: str,
    model_id: str | None = None,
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
    # 报告人：设置里的姓名 → 账号显示名 → 用户名
    reporter = (settings.report_owner_name or "").strip()
    if not reporter:
        user_row = await session.scalar(select(User).where(User.username == owner))
        reporter = (user_row.display_name if user_row else "").strip() or owner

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
            select(Note)
            .where(Note.owner == owner)
            .order_by(Note.updated_at.desc())
        )
    )
    git_histories = list(
        await session.scalars(
            select(ProjectGitHistory).where(ProjectGitHistory.owner == owner)
        )
    )

    header = _header(settings.report_group_name, view, start, end)
    previous_plan = await _previous_report_plan(session, owner, view, start)
    prompt = build_prompt(
        view,
        start,
        end,
        reporter,
        header,
        todos,
        projects,
        notes,
        git_histories,
        previous_plan,
        excluded_todo_names={
            name
            for name in (
                settings.auto_weekly_todo,
                settings.auto_monthly_todo,
                settings.auto_yearly_todo,
            )
            if name
        },
    )
    client = settings_service.ai_client_for(settings, "report", get_settings())
    if model_id:
        model = settings_service.current_ai_model(settings, model_id)
        if model is None:
            raise ApiError.bad_request("选择 AI 模型不存在，请刷新设置后重试")
        client = AiClient.from_model(model, get_settings())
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
        content=_clean_output(content) + chr(10),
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
    return (
        f"{name}{start.month:02d}{start.day:02d}"
        f"-{end.month:02d}{end.day:02d}"
    )
