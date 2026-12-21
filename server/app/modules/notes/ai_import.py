"""AI 相关能力：待办导入识别、文档润色、摘要生成。

提示词与归一化规则和插件保持一致，保证同样的粘贴内容得到接近的结果。
"""

import json
import re
import unicodedata
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ai import AiClient
from app.core.config import get_settings
from app.core.errors import ApiError
from app.modules.notes.models import Note
from app.modules.notes.schemas import AiImportRow
from app.modules.projects.models import Project
from app.modules.settings import service as settings_service
from app.modules.todos.models import Todo

MAX_ROWS = 200
MAX_PROJECTS_IN_PROMPT = 100
SUMMARY_INPUT_LIMIT = 12000
MAX_NOTE_CONTEXT_CHARS = 2500
MAX_LINKED_TODOS = 10
MAX_TODO_DETAIL_CHARS = 160
MAX_PROJECT_NOTE_CHARS = 500

NOTE_SUMMARY_PROMPT = (
    "你是文档摘要助手。阅读用户提供的 Markdown 文档，"
    "用 2-4 句话概括文档要解决的问题和关键结论，最多 150 字，"
    "直接输出摘要正文，不要前缀、解释或代码围栏。"
)

EDIT_PROMPT = """你是 Markdown 文档编辑助手。根据用户的修改意见改写文档，保留原有 Markdown 结构、代码块、表格、链接和图片。
只输出修改后的完整 Markdown 正文，不要输出解释、前言、后缀或代码围栏，也不要把文档标题写进正文。
不要虚构用户没有提供的事实；用户没有要求修改的内容尽量保持原样。"""

GENERIC_SUFFIXES = ("管理", "系统", "平台", "模块", "功能")

ACTION_WORDS = (
    "编辑", "新增", "添加", "删除", "查看", "详情", "列表", "页面", "导出", "导入",
    "设置", "配置", "查询", "审核", "发布", "预览", "修改", "更新", "维护", "管理", "搜索",
)

CONTENT_STOP_TERMS = {
    "列表", "页面", "详情", "数据", "问题", "功能", "优化", "调整", "增加", "修改", "编辑",
    "管理", "系统", "平台", "模块", "统计", "操作", "导出", "导入", "设置", "配置", "查询",
}

YEARLESS_DATE = re.compile(
    r"^(\d{1,2})月(\d{1,2})日(?:\s+(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?$"
)


def _key(value: str | None) -> str:
    """NFKC 归一后去掉空白和标点，用于比较同义写法。"""
    if not value:
        return ""
    normalized = unicodedata.normalize("NFKC", value)
    return re.sub(r"[\s\W_]+", "", normalized).lower()


def _core_key(key: str) -> str:
    """去掉“管理/系统”等通用后缀，至少保留 2 个字。"""
    result = key
    changed = True
    while changed:
        changed = False
        for suffix in GENERIC_SUFFIXES:
            if result.endswith(suffix) and len(result) - len(suffix) >= 2:
                result = result[: -len(suffix)]
                changed = True
    return result


def _strip_actions(key: str) -> str:
    result = key
    changed = True
    while changed:
        changed = False
        for word in ACTION_WORDS:
            if len(result) - len(word) < 2:
                continue
            if result.startswith(word):
                result = result[len(word) :]
                changed = True
            elif result.endswith(word):
                result = result[: -len(word)]
                changed = True
    return result


def _terms_of(name: str) -> list[str]:
    """模块名里的业务词，例如“考试&调研”拆出“考试”“调研”。"""
    normalized = unicodedata.normalize("NFKC", name).lower()
    terms: list[str] = []
    for part in re.split(r"[\s\W_]+", normalized):
        if len(part) >= 2 and part not in terms:
            terms.append(part)
    return terms


class NameMatcher:
    """把模型输出的近义项目/模块名对回库里已有的名称。"""

    def __init__(self, values: list[str] | None, allow_partial: bool) -> None:
        self.allow_partial = allow_partial
        self.names = [value for value in (values or []) if value and value.strip()]
        self.by_key: dict[str, str] = {}
        self.by_core: dict[str, str] = {}
        self.ambiguous_keys: set[str] = set()
        self.ambiguous_cores: set[str] = set()
        for name in self.names:
            name_key = _key(name)
            if not name_key:
                continue
            self._register(self.by_key, self.ambiguous_keys, name_key, name)
            self._register(self.by_core, self.ambiguous_cores, _core_key(name_key), name)

    @staticmethod
    def _register(
        mapping: dict[str, str], ambiguous: set[str], key: str, name: str
    ) -> None:
        if not key or key in ambiguous:
            return
        previous = mapping.get(key)
        if previous is None:
            mapping[key] = name
        elif previous != name:
            # 同一个键对应多个现有名称时不猜
            mapping.pop(key, None)
            ambiguous.add(key)

    def match(self, value: str | None) -> str:
        if not value or not value.strip():
            return value or ""
        value_key = _key(value)
        if not value_key:
            return value
        hit = self.by_key.get(value_key)
        if hit:
            return hit
        hit = self.by_core.get(_core_key(value_key))
        if hit:
            return hit
        if self.allow_partial:
            return self._partial(value_key, value)
        return value

    def _partial(self, value_key: str, fallback: str) -> str:
        hit = self._containment(value_key)
        if hit is not None:
            return hit or fallback
        stripped = _strip_actions(value_key)
        if stripped != value_key:
            exact = self.by_key.get(stripped) or self.by_core.get(_core_key(stripped))
            if exact:
                return exact
            hit = self._containment(stripped)
            if hit is not None:
                return hit or fallback
        hit = self._term_match(value_key)
        if hit is None:
            return fallback
        return hit or fallback

    def _containment(self, value_key: str) -> str | None:
        """None=无匹配，""=多个都匹配（不猜），其他=命中的名称。"""
        hit: str | None = None
        for name in self.names:
            name_key = _key(name)
            shorter, longer = (
                (value_key, name_key)
                if len(value_key) <= len(name_key)
                else (name_key, value_key)
            )
            if len(shorter) < 2 or shorter not in longer:
                continue
            if len(longer) - len(shorter) > 2:
                continue
            if hit is not None and hit != name:
                return ""
            hit = name
        return hit

    def _term_match(self, value_key: str) -> str | None:
        hit: str | None = None
        best = 0
        for name in self.names:
            for term in _terms_of(name):
                if term not in value_key:
                    continue
                if len(term) > best:
                    best = len(term)
                    hit = name
                elif len(term) == best and name != hit:
                    return ""
        return hit

    def match_content(self, title: str, detail: str) -> str:
        """模型没给模块时，用标题/详情里的业务词补一个最贴近的已有模块。"""
        content_key = _key(f"{title or ''} {detail or ''}")
        if not content_key:
            return ""
        hit = ""
        best = 0
        for name in self.names:
            name_key = _key(name)
            score = self._score_content(content_key, name_key)
            for term in _terms_of(name):
                score = max(score, self._score_content(content_key, term))
            if score == 0:
                continue
            if score > best:
                best = score
                hit = name
            elif score == best and name != hit:
                return ""
        return hit

    @staticmethod
    def _score_content(content_key: str, term: str) -> int:
        score = 0
        for candidate in (term, _core_key(term)):
            if len(candidate) < 2 or candidate in CONTENT_STOP_TERMS:
                continue
            if candidate in content_key:
                score = max(score, len(candidate))
        return score


async def _client(session: AsyncSession, owner: str, feature: str) -> AiClient:
    settings = await settings_service.get_settings(session, owner)
    return settings_service.ai_client_for(settings, feature, get_settings())


def _flatten_text(value: str | None, limit: int) -> str:
    text = " ".join((value or "").split())
    if len(text) > limit:
        return text[:limit].rstrip() + "…"
    return text


async def _note_context(
    session: AsyncSession, owner: str, note_name: str | None, *, include_todos: bool
) -> str:
    """加载文档归属与关联待办，给 AI 改文档/生成摘要提供工作台背景。"""
    name = (note_name or "").strip()
    if not name:
        return ""
    note = await session.scalar(
        select(Note).where(Note.owner == owner, Note.name == name)
    )
    if note is None:
        return ""
    lines: list[str] = []
    if note.project:
        project = await session.scalar(
            select(Project).where(Project.owner == owner, Project.name == note.project)
        )
        if project is not None:
            title = project.title
            if project.modules:
                title += f"（项目模块：{'、'.join(project.modules[:20])}）"
            lines.append(f"所属项目：{title}")
            if project.note:
                lines.append(
                    f"项目说明：{_flatten_text(project.note, MAX_PROJECT_NOTE_CHARS)}"
                )
        else:
            lines.append("所属项目：原项目已删除")
    if note.module:
        lines.append(f"所属模块：{note.module}")
    if note.tags:
        lines.append(f"标签：{'、'.join(note.tags)}")
    if include_todos and note.todos:
        todo_names = [str(item) for item in note.todos if str(item).strip()][
            :MAX_LINKED_TODOS
        ]
        todos = list(
            await session.scalars(
                select(Todo).where(Todo.owner == owner, Todo.name.in_(todo_names))
            )
        )
        by_name = {todo.name: todo for todo in todos}
        ordered = [by_name[name] for name in todo_names if name in by_name]
        if ordered:
            lines.append("关联待办：")
            for todo in ordered:
                line = f"- {todo.title}"
                if todo.detail:
                    line += f"（{_flatten_text(todo.detail, MAX_TODO_DETAIL_CHARS)}）"
                if todo.completed:
                    line += " [已完成]"
                lines.append(line)
    text = "\n".join(lines)
    if len(text) > MAX_NOTE_CONTEXT_CHARS:
        text = text[:MAX_NOTE_CONTEXT_CHARS].rstrip() + "\n…（已截断）"
    return text


async def edit_document(
    session: AsyncSession,
    owner: str,
    title: str | None,
    content: str,
    instruction: str,
    note_name: str | None = None,
) -> str:
    client = await _client(session, owner, "note_edit")
    context = await _note_context(session, owner, note_name, include_todos=True)
    prompt_parts: list[str] = []
    if context:
        prompt_parts.append(
            f"文档归属与关联信息（仅供理解背景，不要改动文档属性）：\n{context}\n\n"
        )
    if title and title.strip():
        prompt_parts.append(f"文档标题：{title.strip()}\n")
    prompt_parts.append(f"修改意见：{instruction.strip()}\n\n文档正文：\n{content}")
    raw = await client.chat(
        [
            {"role": "system", "content": EDIT_PROMPT},
            {"role": "user", "content": "".join(prompt_parts)},
        ]
    )
    return _clean_document(raw)


def _clean_document(raw: str) -> str:
    body = (raw or "").strip()
    if body.startswith("```"):
        newline = body.find("\n")
        if newline >= 0:
            body = body[newline + 1 :].strip()
        if body.endswith("```"):
            body = body[:-3].strip()
    if not body:
        raise ApiError(502, "AI_BAD_OUTPUT", "AI 返回内容为空，请重试")
    return body + "\n"


async def summarize(
    session: AsyncSession,
    owner: str,
    title: str,
    content: str,
    note_name: str | None = None,
) -> str:
    text = content.strip()
    if not text:
        raise ApiError.bad_request("文档内容为空，无法生成摘要")
    if len(text) > 200_000:
        raise ApiError.bad_request("文档内容过长，无法生成摘要")
    if len(text) > SUMMARY_INPUT_LIMIT:
        text = text[:9000] + "\n...\n" + text[-3000:]
    context = await _note_context(session, owner, note_name, include_todos=False)
    user_text = ""
    if context:
        user_text += f"文档背景（仅供理解，摘要不必照抄）：\n{context}\n\n"
    user_text += (f"标题：{title}\n\n" if title else "") + f"正文：\n{text}"
    client = await _client(session, owner, "note_summary")
    summary = (
        await client.chat(
            [
                {"role": "system", "content": NOTE_SUMMARY_PROMPT},
                {"role": "user", "content": user_text},
            ]
        )
    ).strip()
    if not summary:
        raise ApiError(502, "AI_EMPTY", "AI 没有返回摘要，请重试")
    return summary


async def analyze(
    session: AsyncSession, owner: str, text: str, target_project: str | None
) -> list[AiImportRow]:
    projects = list(
        await session.scalars(
            select(Project)
            .where(Project.owner == owner)
            .order_by(Project.created_at.asc())
            .limit(MAX_PROJECTS_IN_PROMPT)
        )
    )
    # 目标项目单独查，不受提示词前 100 个的限制
    target = None
    if target_project:
        target = await session.scalar(
            select(Project).where(
                Project.owner == owner, Project.name == target_project
            )
        )
    prompt = _build_prompt(projects, target)
    client = await _client(session, owner, "todo_import")
    output = await client.chat(
        [
            {"role": "system", "content": prompt},
            {"role": "user", "content": text},
        ]
    )
    return _parse_rows(output, projects, target)


def _build_prompt(projects: list[Project], target: Project | None) -> str:
    lines = [
        "你是待办导入助手。请把用户粘贴的表格内容整理成待办清单。",
        "用户已有的项目和模块（归并同义写法时必须逐字使用下列名称）：",
    ]
    if not projects:
        lines.append("（暂无项目和模块）")
    for project in projects:
        modules = "、".join(project.modules or [])
        lines.append(f"- {project.title}" + (f"：{modules}" if modules else ""))
    if target is not None:
        lines.append(f"本次导入的目标项目：{target.title}，项目统一输出这个名字。")
        if target.modules:
            lines.append(
                f"该项目的已有模块：{'、'.join(target.modules)}。\n"
                "每条待办优先归入上述模块；都不覆盖时才起新的 2–6 字名词模块名。"
            )
        else:
            lines.append(
                "该项目还没有模块：按待办所属的业务对象起 2–6 字的名词模块名，不要按动作或页面起名。"
            )
    year = str(date.today().year)
    lines.append(
        f"""规则：
1. 列顺序不固定、可能缺列；不要按第几列猜，逐列读内容判断。表头可能缺失或错位，以单元格内容为准。
2. 项目是较宽的工作领域，模块是项目内更小的业务分区，待办是一件事。不要把长描述当项目 / 模块，也不要把项目 / 模块名当待办。
3. 项目只能输出上面列表里的已有名称；对不上就留空（未分类），不要新建项目。同义、简称、多字少字、词序、全半角、空格标点、通用后缀（管理 / 系统 / 平台 / 模块 / 功能）都算同一个，输出已有名称原文。
4. 模块必须填写，是业务分区，不是动作或页面。优先归入同一项目已有模块（培训机构→培训，编辑考试 / 考试详情→考试&调研）。分类树、列表、详情、页面是组件词，不能当模块：课程里的左侧分类树归入课程。原文模块列为空也要按标题 / 详情判断，不得留空。已有模块都不覆盖时才起新的 2–6 字名词模块名；同类待办用同一个模块名。
5. 状态、负责人、优先级、功能、页面、菜单等无关列直接丢弃。详情只收描述 / 备注 / 问题描述这类对需求或 bug 的具体说明；可总结提炼、分点排版，意思不变，不编造。功能名 / 页面名 / 模块名不当详情；详情与模块 / 项目相同、或已包含在标题里时留空。
6. 标题要能独立看懂：功能名 / 页面名 + 问题或需求描述合并成一句；可理顺但不改意思，不要把整段长文塞进标题。每行一条待办，不合并、不拆分。从 Excel 复制时，单元格内的换行会被双引号包住，属于同一格；不要拆行，也不要把外层引号写进结果。
7. 创建时间只在原文明确给出时填，格式“YYYY-MM-DD HH:mm”，只有日期时“YYYY-MM-DD”；没有年份（例如“7月14日”）按 {year} 补全；截止 / 完成 / 更新日期不算；没有就空。
8. 姓名只取“姓名 / 提出人 / 反馈人 / 提单人 / 提交人 / 报告人 / 谁提的”列；负责人 / 处理人 / 指派人不算；保留原文。
9. 上一行描述的分点续行（例如以“2、”“如”“其次”开头）并入上一行详情，不要单独生成待办。
10. 长度上限：项目 200、模块 32、待办 200、详情 5000、姓名 64 字。
11. 只输出 JSON 数组，不要解释或 Markdown 代码块，格式：
[{{"项目":"项目名或空字符串","模块":"模块名或空字符串","待办":"待办标题","详情":"详情或空字符串","创建时间":"创建时间或空字符串","姓名":"姓名或空字符串"}}]
示例 1（备注列在中间，时间列在开头，还有截止日期和负责人）：
输入：
2026/11/9 08:30	备注：先看现有分类	讲师库	调整归档页分类树	截止 2026-11-20	负责人：李四	个人工作台
输出：
[{{"项目":"个人工作台","模块":"讲师库","待办":"调整归档页分类树","详情":"先看现有分类","创建时间":"2026-11-09 08:30","姓名":""}}]
示例 2（姓名、日期、项目、模块、功能、问题描述）：
输入：
林美凤	7月14日	讲师库管理	讲师库	新增内部讲师	讲师级别没有办法自定义
输出：
[{{"项目":"讲师库管理","模块":"讲师库","待办":"新增内部讲师时讲师级别无法自定义","详情":"","创建时间":"{year}-07-14","姓名":"林美凤"}}]"""
    )
    return "\n".join(lines)


def _parse_rows(
    output: str, projects: list[Project], target: Project | None
) -> list[AiImportRow]:
    start = output.find("[")
    end = output.rfind("]")
    if start < 0 or end <= start:
        raise ApiError(502, "AI_BAD_OUTPUT", "AI 返回内容无法解析，请重试或改用规则识别")
    try:
        raw_rows = json.loads(output[start : end + 1])
    except ValueError as error:
        raise ApiError(
            502, "AI_BAD_OUTPUT", "AI 返回内容无法解析，请重试或改用规则识别"
        ) from error
    if not isinstance(raw_rows, list):
        raise ApiError(502, "AI_BAD_OUTPUT", "AI 返回内容无法解析，请重试或改用规则识别")

    rows: list[AiImportRow] = []
    for raw in raw_rows:
        if not isinstance(raw, dict):
            continue
        title = str(_pick(raw, "待办", "待办标题", "title", "todo") or "").strip()
        if not title:
            continue
        rows.append(
            AiImportRow(
                project=str(_pick(raw, "项目", "project") or "").strip(),
                module=str(_pick(raw, "模块", "module") or "").strip(),
                title=title[:200],
                detail=str(
                    _pick(
                        raw,
                        "详情",
                        "描述",
                        "详细描述",
                        "说明",
                        "备注",
                        "问题描述",
                        "detail",
                        "description",
                    )
                    or ""
                )[:5000],
                created_at=_normalize_created(
                    _pick(raw, "创建时间", "创建日期", "createdAt", "created")
                ),
                reporter=str(
                    _pick(raw, "姓名", "提出人", "反馈人", "提交人", "reporter", "name")
                    or ""
                )[:64],
            )
        )
    if len(rows) > MAX_ROWS:
        raise ApiError.bad_request(f"AI 识别结果超过 {MAX_ROWS} 行，请分批导入")
    return _canonicalize(rows, projects, target)


def _canonicalize(
    rows: list[AiImportRow], projects: list[Project], target: Project | None
) -> list[AiImportRow]:
    """把近义写法对回库里已有名称，避免导入后多建重复项目/模块。"""
    project_names: list[str] = []
    modules_by_project: dict[str, NameMatcher] = {}
    for project in projects:
        if not project.title:
            continue
        project_names.append(project.title)
        if project.modules:
            modules_by_project[project.title] = NameMatcher(project.modules, True)
    project_matcher = NameMatcher(project_names, False)
    target_title = target.title if target is not None else None
    target_modules = (
        NameMatcher(target.modules, True) if target is not None else None
    )

    canonical: list[AiImportRow] = []
    for row in rows:
        project = target_title if target_title else project_matcher.match(row.project)
        module = row.module
        module_matcher = target_modules if target_title else modules_by_project.get(project)
        if module_matcher is not None and module.strip():
            module = module_matcher.match(module)
        if module_matcher is not None and not module.strip():
            module = module_matcher.match_content(row.title, row.detail)
        detail = row.detail
        detail_key = _key(detail)
        if detail_key and (
            detail_key == _key(module)
            or detail_key == _key(row.module)
            or detail_key == _key(project)
            or detail_key in _key(row.title)
        ):
            detail = ""
        canonical.append(
            AiImportRow(
                project=project,
                module=module[:32],
                title=row.title,
                detail=detail,
                created_at=row.created_at,
                reporter=row.reporter,
            )
        )
    return canonical


def _pick(raw: dict, *keys: str):
    for key in keys:
        if key in raw and raw[key] not in (None, ""):
            return raw[key]
    return None


def _normalize_created(value) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    parsed = _parse_iso(text)
    if parsed is not None:
        return parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")
    for pattern in (
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d %H:%M:%S",
        "%Y-%m-%d",
        "%Y/%m/%d",
    ):
        try:
            parsed = datetime.strptime(text, pattern)
        except ValueError:
            continue
        return parsed.astimezone().astimezone(UTC).isoformat().replace("+00:00", "Z")
    return _normalize_yearless(text)


def _parse_iso(text: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _normalize_yearless(text: str) -> str | None:
    """模型可能原样返回“7月14日”，按当年补全。"""
    matched = YEARLESS_DATE.match(text)
    if not matched:
        return None
    try:
        value = datetime(
            date.today().year,
            int(matched.group(1)),
            int(matched.group(2)),
            int(matched.group(3) or 0),
            int(matched.group(4) or 0),
            int(matched.group(5) or 0),
        )
    except ValueError:
        return None
    return value.astimezone().astimezone(UTC).isoformat().replace("+00:00", "Z")
