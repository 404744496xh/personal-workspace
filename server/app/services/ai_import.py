"""AI 相关能力：待办导入识别、文档润色、摘要生成。

提示词与插件保持一致，保证同样的粘贴内容得到接近的结果。
"""

import json
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import ApiError
from app.config import get_settings
from app.models.project import Project
from app.schemas.misc import AiImportRow
from app.services import settings as settings_service
from app.services.ai import AiClient

MAX_ROWS = 200
MAX_PROJECTS_IN_PROMPT = 100
SUMMARY_INPUT_LIMIT = 12000

NOTE_SUMMARY_PROMPT = (
    "你是文档摘要助手。阅读用户提供的 Markdown 文档，"
    "用 1-2 句话概括文档要解决的问题、关键结论或计划，"
    "不超过 120 字，直接输出摘要正文，不要前缀、解释或代码围栏。"
)

EDIT_PROMPT = """你是 Markdown 文档编辑助手。根据用户的修改意见改写文档，保留原有 Markdown 结构、代码块、表格、链接和图片。
只输出修改后的完整 Markdown 正文，不要输出解释、前言、后缀或代码围栏，也不要把文档标题写进正文。
不要虚构用户没有提供的事实；用户没有要求修改的内容尽量保持原样。"""


async def _client(session: AsyncSession, owner: str) -> AiClient:
    settings = await settings_service.get_settings(session, owner)
    return AiClient.from_settings_row(settings.model_dump(), get_settings())


async def edit_document(
    session: AsyncSession, owner: str, title: str | None, content: str, instruction: str
) -> str:
    client = await _client(session, owner)
    prompt_parts: list[str] = []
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
    session: AsyncSession, owner: str, title: str, content: str
) -> str:
    text = content.strip()
    if not text:
        raise ApiError.bad_request("文档内容为空，无法生成摘要")
    if len(text) > 200_000:
        raise ApiError.bad_request("文档内容过长，无法生成摘要")
    if len(text) > SUMMARY_INPUT_LIMIT:
        text = text[:9000] + "\n...\n" + text[-3000:]
    user_text = (f"标题：{title}\n\n" if title else "") + f"正文：\n{text}"
    client = await _client(session, owner)
    summary = (await client.chat(
        [
            {"role": "system", "content": NOTE_SUMMARY_PROMPT},
            {"role": "user", "content": user_text},
        ]
    )).strip()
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
    target = None
    if target_project:
        target = next(
            (project for project in projects if project.name == target_project), None
        )
    prompt = _build_prompt(projects, target)
    client = await _client(session, owner)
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
4. 模块必须填写，是业务分区，不是动作或页面。优先归入同一项目已有模块。分类树、列表、详情、页面是组件词，不能当模块。原文模块列为空也要按标题 / 详情判断，不得留空。已有模块都不覆盖时才起新的 2–6 字名词模块名；同类待办用同一个模块名。
5. 状态、负责人、优先级、功能、页面、菜单等无关列直接丢弃。详情只收描述 / 备注 / 问题描述这类对需求或 bug 的具体说明；可总结提炼、分点排版，意思不变，不编造。功能名 / 页面名 / 模块名不当详情；详情与模块 / 项目相同、或已包含在标题里时留空。
6. 标题要能独立看懂：功能名 / 页面名 + 问题或需求描述合并成一句；可理顺但不改意思，不要把整段长文塞进标题。每行一条待办，不合并、不拆分。从 Excel 复制时，单元格内的换行会被双引号包住，属于同一格；不要拆行，也不要把外层引号写进结果。
7. 创建时间只在原文明确给出时填，格式“YYYY-MM-DD HH:mm”，只有日期时“YYYY-MM-DD”；没有年份（例如“7月14日”）按 {year} 补全；截止 / 完成 / 更新日期不算；没有就空。
8. 姓名只取“姓名 / 提出人 / 反馈人 / 提单人 / 提交人 / 报告人 / 谁提的”列；负责人 / 处理人 / 指派人不算；保留原文。
9. 上一行描述的分点续行（例如以“2、”“如”“其次”开头）并入上一行详情，不要单独生成待办。
10. 长度上限：项目 200、模块 32、待办 200、详情 5000、姓名 64 字。
11. 只输出 JSON 数组，不要解释或 Markdown 代码块，格式：
[{{"项目":"项目名或空字符串","模块":"模块名或空字符串","待办":"待办标题","详情":"详情或空字符串","创建时间":"创建时间或空字符串","姓名":"姓名或空字符串"}}]"""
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
    if len(raw_rows) > MAX_ROWS:
        raise ApiError.bad_request(f"AI 识别结果超过 {MAX_ROWS} 行，请分批导入")

    by_title = {project.title: project for project in projects}
    by_name = {project.name: project for project in projects}
    target_title = target.title if target is not None else ""
    rows: list[AiImportRow] = []
    for raw in raw_rows:
        if not isinstance(raw, dict):
            continue
        project_name = str(_pick(raw, "项目", "project") or "").strip()
        project = by_title.get(project_name) or by_name.get(project_name)
        if project is None and target_title and not project_name:
            project = target
        title = str(_pick(raw, "待办", "title") or "").strip()
        if not title:
            continue
        module = str(_pick(raw, "模块", "module") or "").strip()[:32]
        detail = str(_pick(raw, "详情", "detail") or "").strip()
        reporter = str(_pick(raw, "姓名", "reporter") or "").strip()[:64]
        if detail and (
            detail in {title, module, project.title if project else ""}
        ):
            detail = ""
        rows.append(
            AiImportRow(
                project=project.title if project else "",
                module=module,
                title=title[:200],
                detail=detail[:5000],
                created_at=_normalize_created(_pick(raw, "创建时间", "createdAt")),
                reporter=reporter,
            )
        )
    return rows


def _pick(raw: dict, *keys: str):
    for key in keys:
        if key in raw and raw[key] not in (None, ""):
            return raw[key]
    return None


def _normalize_created(value) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    for pattern in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(text, pattern)
        except ValueError:
            continue
        return parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return None
