"""待办读写与重复任务。

行为刻意对齐插件：
- completed 与 dismissed 互斥
- 重复任务必须有截止日期，完成当前条后自动生成下一条，取消完成时回滚未改动的自动条
- AGENT 来源只能在创建时记录为已完成
"""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import parse_iso_datetime, utcnow
from app.core.errors import ApiError
from app.modules.changes.service import append_change
from app.modules.diagrams import service as diagrams
from app.modules.notes.service import remove_todo_refs
from app.modules.projects.models import Project
from app.modules.projects.service import normalize_source, trim_to_null
from app.modules.projects.status import status_of
from app.modules.todos.models import Todo
from app.modules.todos.schemas import TodoUpsertRequest
from app.modules.todos.views import todo_view

RECURRENCE_VALUES = {"NONE", "DAILY", "WEEKLY", "MONTHLY", "YEARLY"}


def normalize_project(value: str | None) -> str | None:
    return trim_to_null(value)


def normalize_module(project: str | None, module: str | None) -> str | None:
    if not project or not module or not module.strip():
        return None
    return module.strip()


def normalize_recurrence(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    normalized = value.strip().upper()
    return normalized if normalized in RECURRENCE_VALUES else None


def normalize_due_date(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    text = value.strip()
    try:
        date.fromisoformat(text)
    except ValueError as error:
        raise ApiError.bad_request("截止日期格式应为 YYYY-MM-DD") from error
    return text


def is_recurring(todo: Todo) -> bool:
    return bool(todo.recurrence) and todo.recurrence != "NONE"


async def _lookup_project(
    session: AsyncSession, owner: str, name: str | None
) -> Project | None:
    if not name:
        return None
    return await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == name)
    )


def _validate_module(todo: Todo, project: Project | None) -> None:
    if not todo.module:
        return
    if project is None or todo.module not in (project.modules or []):
        # 和插件一致：标签不属于项目时丢弃标签，不让整条待办写入失败
        todo.module = None


async def get_todo(session: AsyncSession, owner: str, name: str) -> Todo:
    todo = await session.scalar(
        select(Todo).where(Todo.owner == owner, Todo.name == name)
    )
    if todo is None:
        raise ApiError.not_found()
    return todo


async def list_todos(
    session: AsyncSession,
    owner: str,
    keyword: str,
    status: str,
    priority: str,
    page: int,
    size: int,
) -> tuple[list[Todo], int]:
    conditions = [Todo.owner == owner]
    if keyword:
        needle = f"%{keyword}%"
        conditions.append(
            or_(
                Todo.title.ilike(needle),
                Todo.detail.ilike(needle),
                Todo.reporter.ilike(needle),
            )
        )
    if status == "OPEN":
        conditions.append(Todo.completed.is_(False))
        conditions.append(Todo.dismissed.is_(False))
    elif status == "DONE":
        conditions.append(Todo.completed.is_(True))
    elif status == "DISMISSED":
        conditions.append(Todo.dismissed.is_(True))
    if priority:
        conditions.append(Todo.priority == priority)

    total = await session.scalar(select(func.count()).select_from(Todo).where(*conditions))
    items = await session.scalars(
        select(Todo)
        .where(*conditions)
        .order_by(Todo.created_at.desc(), Todo.name.asc())
        .offset((page - 1) * size)
        .limit(size)
    )
    return list(items), int(total or 0)


def _apply(
    todo: Todo,
    owner: str,
    payload: TodoUpsertRequest,
    creating: bool,
    project: Project | None,
) -> None:
    todo.owner = owner
    todo.title = payload.title
    todo.detail = payload.detail or ""
    todo.priority = payload.priority
    todo.project = normalize_project(payload.project)
    todo.module = normalize_module(todo.project, payload.module)
    if creating or payload.reporter is not None:
        todo.reporter = trim_to_null(payload.reporter)
    todo.due_date = normalize_due_date(payload.due_date)

    recurrence = normalize_recurrence(payload.recurrence)
    if recurrence is not None:
        todo.recurrence = recurrence
    elif creating:
        todo.recurrence = "NONE"
    if is_recurring(todo):
        if todo.due_date is None:
            raise ApiError.bad_request("重复任务需要设置截止日期")
        if todo.series_id is None:
            todo.series_id = str(uuid4())
    elif creating:
        todo.series_id = None

    if creating or payload.created_at is not None:
        if payload.created_at and payload.created_at.strip():
            try:
                todo.created_at = parse_iso_datetime(payload.created_at) or utcnow()
            except ValueError as error:
                raise ApiError.bad_request(str(error)) from error
        elif creating:
            todo.created_at = utcnow()

    requested_dismissed = bool(payload.dismissed)
    if requested_dismissed and payload.completed:
        raise ApiError.bad_request("completed 与 dismissed 不能同时为 true")
    if creating or payload.dismissed is not None:
        was_dismissed = todo.dismissed
        todo.dismissed = requested_dismissed
        if requested_dismissed:
            todo.completed = False
            todo.completed_at = None
            if not was_dismissed or todo.dismissed_at is None:
                todo.dismissed_at = utcnow()
        else:
            todo.dismissed_at = None

    if creating:
        target_completed: bool | None = bool(payload.completed)
    else:
        target_completed = payload.completed
    if target_completed is not None:
        was_completed = todo.completed
        if creating or target_completed != was_completed:
            todo.completed = target_completed
            todo.completed_at = utcnow() if target_completed else None
        if target_completed:
            todo.dismissed = False
            todo.dismissed_at = None

    if creating or payload.pinned is not None:
        todo.pinned = bool(payload.pinned)

    if creating:
        todo.source = normalize_source(payload.source)
        if todo.source == "AGENT" and not todo.completed:
            raise ApiError.bad_request("Agent 来源的待办只能记录为已完成")

    _validate_module(todo, project)


async def create_todo(
    session: AsyncSession, owner: str, payload: TodoUpsertRequest
) -> Todo:
    project = await _lookup_project(session, owner, normalize_project(payload.project))
    todo = Todo(name=str(uuid4()))
    _apply(todo, owner, payload, creating=True, project=project)
    todo.project_status = status_of(project) if project else None
    session.add(todo)
    await session.commit()
    await session.refresh(todo)
    await _log_change(session, todo)
    return todo


async def update_todo(
    session: AsyncSession, owner: str, name: str, payload: TodoUpsertRequest
) -> Todo:
    todo = await get_todo(session, owner, name)
    was_completed = todo.completed
    previous_project = todo.project

    project = await _lookup_project(session, owner, normalize_project(payload.project))
    _apply(todo, owner, payload, creating=False, project=project)

    if todo.project is None:
        todo.project_status = None
    elif previous_project != todo.project or todo.project_status is None:
        if project is not None:
            todo.project_status = status_of(project)

    await session.commit()
    await session.refresh(todo)

    if not was_completed and todo.completed and is_recurring(todo):
        await _create_next_occurrence(session, todo)
    elif was_completed and not todo.completed:
        await _remove_generated_next(session, todo)

    await session.refresh(todo)
    await _log_change(session, todo)
    return todo


async def complete_todo(session: AsyncSession, owner: str, name: str) -> Todo | None:
    """把指定待办标记为完成；不存在、已完成或已忽略时保持原样。"""
    if not name:
        return None
    todo = await session.scalar(
        select(Todo).where(Todo.owner == owner, Todo.name == name)
    )
    if todo is None or todo.completed or todo.dismissed:
        return None
    todo.completed = True
    todo.completed_at = utcnow()
    await session.commit()
    await session.refresh(todo)
    if is_recurring(todo):
        await _create_next_occurrence(session, todo)
    await session.refresh(todo)
    await _log_change(session, todo)
    return todo


async def delete_todo(session: AsyncSession, owner: str, name: str) -> None:
    todo = await get_todo(session, owner, name)
    await session.delete(todo)
    await session.commit()
    await remove_todo_refs(session, owner, name)
    await diagrams.remove_todo_refs(session, owner, name)
    await append_change(session, owner, "todo", name, deleted=True)


async def _log_change(session: AsyncSession, todo: Todo) -> None:
    await append_change(
        session,
        todo.owner,
        "todo",
        todo.name,
        payload=todo_view(todo).model_dump(by_alias=True),
    )


def _local_date_of(value: datetime | None) -> date:
    """把入库时间换算成服务器本地日期；SQLite 可能返回不带时区的 UTC。"""
    if value is None:
        return date.today()
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone().date()


def next_due_date(
    due_date: str, recurrence: str, today: date | None = None
) -> str | None:
    """跳到 reference 日之后的下一个周期；跳过已经过去的中间周期。"""
    try:
        next_date = date.fromisoformat(due_date)
    except ValueError:
        return None
    reference = today or date.today()
    while True:
        if recurrence == "DAILY":
            next_date = next_date + timedelta(days=1)
        elif recurrence == "WEEKLY":
            next_date = next_date + timedelta(weeks=1)
        elif recurrence == "MONTHLY":
            next_date = _add_months(next_date, 1)
        elif recurrence == "YEARLY":
            next_date = _add_months(next_date, 12)
        else:
            return None
        if next_date > reference:
            return next_date.isoformat()


def _add_months(value: date, months: int) -> date:
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    # 月末日期回退到目标月最后一天，例如 1-31 + 1 月 -> 2-28
    for day in (value.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    return date(year, month, 1)


async def _create_next_occurrence(session: AsyncSession, source: Todo) -> None:
    if not is_recurring(source) or not source.due_date or not source.series_id:
        return
    next_due = next_due_date(source.due_date, source.recurrence)
    if next_due is None:
        return
    existing = await session.scalar(
        select(Todo).where(
            Todo.owner == source.owner,
            Todo.series_id == source.series_id,
            Todo.due_date == next_due,
        )
    )
    if existing is not None:
        return

    project = await _lookup_project(session, source.owner, source.project)
    next_todo = Todo(
        name=str(uuid4()),
        owner=source.owner,
        title=source.title,
        detail=source.detail,
        priority=source.priority,
        project=source.project,
        module=source.module,
        project_status=status_of(project) if project else None,
        reporter=source.reporter,
        due_date=next_due,
        completed=False,
        dismissed=False,
        pinned=False,
        recurrence=source.recurrence,
        series_id=source.series_id,
        auto_generated=True,
        generated_from=source.name,
        created_at=utcnow(),
        source=normalize_source(source.source),
    )
    session.add(next_todo)
    await session.commit()
    await session.refresh(next_todo)
    await _log_change(session, next_todo)


async def _remove_generated_next(session: AsyncSession, source: Todo) -> None:
    children = await session.scalars(
        select(Todo).where(
            Todo.owner == source.owner,
            Todo.generated_from == source.name,
            Todo.auto_generated.is_(True),
            Todo.completed.is_(False),
            Todo.dismissed.is_(False),
        )
    )
    removed: list[str] = []
    for child in children:
        if _is_pristine_generated(child, source):
            removed.append(child.name)
            await session.delete(child)
    await session.commit()
    # 回滚删除也要让增量同步端知道，否则会残留已删的自动待办
    for name in removed:
        await append_change(session, source.owner, "todo", name, deleted=True)


def _is_pristine_generated(child: Todo, source: Todo) -> bool:
    """只回滚没被改过、也没完成的自动条，避免删掉用户动过的数据。"""
    # 和插件的比较字段保持一致：用户改过 reporter/tags/pinned 也算改过，不能回滚
    return (
        child.title == source.title
        and child.detail == source.detail
        and child.priority == source.priority
        and child.project == source.project
        and child.module == source.module
        and child.reporter == source.reporter
        and child.pinned == source.pinned
        # 按自动条生成当天推算下一期，避免几天后再取消完成时因“今天”变化而匹配不上
        and child.due_date
        == next_due_date(
            source.due_date, source.recurrence, today=_local_date_of(child.created_at)
        )
    )
