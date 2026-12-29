"""服务端生成项目架构 wiki：扫描本地仓库 → 模型出语义图 → archify 渲染 → 存项目架构页。

不依赖 ZCode：模型用工作台设置里的 OpenAI 兼容接口，渲染用本机 archify CLI。
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import subprocess
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ai import AiClient
from app.core.config import Settings, get_settings
from app.core.errors import ApiError
from app.modules.projects.models import Project
from app.modules.wiki import repo_scan
from app.modules.wiki import service as wiki
from app.modules.wiki.models import ProjectWiki
from app.modules.wiki.repo_wiki_builders import (
    PageSpec,
    _repository_meta,
    build_architecture,
    build_lifecycle,
    build_sequence,
    build_workflow,
    sanitize_architecture,
    sanitize_workflow,
)
from app.modules.wiki.repo_wiki_markdown import doc_html, markdown_to_html
from app.modules.wiki.repo_wiki_prompts import (
    ARCH_SYSTEM,
    DOC_SYSTEM,
    INVENTORY_SYSTEM,
    LIFECYCLE_SYSTEM,
    REPAIR_SUFFIX,
    SEQUENCE_SYSTEM,
    WORKFLOW_SYSTEM,
)
from app.modules.wiki.schemas import WikiPageUpsertRequest
from app.shared.executables import find_executable

logger = logging.getLogger(__name__)

# 各页面相互独立，并行生成以缩短整份 Wiki 的总耗时；限制并发避免打爆 AI 接口
MAX_PARALLEL_PAGES = 3
# 工作台业务背景只取项目说明；业务规则与状态流转由项目 Wiki 自身覆盖
MAX_WIKI_CONTEXT_CHARS = 8000

__all__ = [
    "PageSpec",
    "archify_dir",
    "build_architecture",
    "build_lifecycle",
    "build_sequence",
    "build_workflow",
    "doc_html",
    "generate",
    "markdown_to_html",
    "pick_repo",
    "sanitize_architecture",
    "sanitize_workflow",
]


def find_archify_dir(settings: Settings | None = None) -> Path | None:
    """按配置和常见位置找 archify；找不到返回 None，由调用方决定是否报错。"""
    current = settings or get_settings()
    configured = current.archify_dir.strip()
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured).expanduser())
    home = Path.home()
    candidates.extend(
        [
            home / ".zcode" / "skills" / "archify",
            home / ".claude" / "skills" / "archify",
            home / ".agents" / "skills" / "archify",
        ]
    )
    for candidate in candidates:
        if (candidate / "bin" / "archify.mjs").is_file():
            return candidate
    return None


def archify_dir() -> Path:
    found = find_archify_dir()
    if found is None:
        raise ApiError.bad_request(
            "找不到 archify 技能目录，请设置 ARCHIFY_DIR 指向包含 bin/archify.mjs 的目录"
        )
    return found


def _node() -> str:
    configured = get_settings().node_binary.strip() or "node"
    return find_executable("node", configured) or configured


def _run_archify(args: list[str], cwd: Path, timeout: int = 300) -> tuple[int, str]:
    command = [_node(), str(archify_dir() / "bin" / "archify.mjs"), *args]
    try:
        result = subprocess.run(
            command,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise ApiError(504, "ARCHIFY_TIMEOUT", "archify 渲染超时") from error
    except OSError as error:
        raise ApiError(502, "ARCHIFY_ERROR", f"无法启动 node：{error}") from error
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def _extract_json(text: str) -> dict[str, Any]:
    body = (text or "").strip()
    if body.startswith("```"):
        body = re.sub(r"^```[a-zA-Z]*\s*", "", body)
        body = re.sub(r"\s*```$", "", body)
    start = body.find("{")
    end = body.rfind("}")
    if start < 0 or end <= start:
        raise ApiError(502, "AI_BAD_OUTPUT", "模型没有返回 JSON")
    try:
        data = json.loads(body[start : end + 1])
    except json.JSONDecodeError as error:
        raise ApiError(502, "AI_BAD_OUTPUT", f"模型返回的 JSON 无法解析：{error}") from error
    if not isinstance(data, dict):
        raise ApiError(502, "AI_BAD_OUTPUT", "模型返回的 JSON 不是对象")
    return data


async def _chat(client: AiClient, messages: list[dict[str, str]], temperature: float = 0) -> str:
    """详细图 JSON 输出慢，超时重试一次。"""
    for attempt in range(2):
        try:
            return await client.chat(messages, temperature=temperature)
        except ApiError as error:
            if attempt == 0 and error.code in ("AI_TIMEOUT", "AI_ERROR"):
                continue
            raise
    raise ApiError(504, "AI_TIMEOUT", "AI 接口超时，请重试")


async def _ask_json(
    client: AiClient, system: str, user: str, *, temperature: float = 0
) -> dict[str, Any]:
    content = await _chat(
        client,
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=temperature,
    )
    return _extract_json(content)


def _files_with_counts(snapshot: repo_scan.RepoSnapshot, files: dict[str, str]) -> str:
    return "\n".join(f"- {path} ({snapshot.line_counts.get(path, 0)} 行)" for path in files)


async def _project_workspace_context(
    _session: AsyncSession, _owner: str, project: Project
) -> str:
    """项目说明（标题 / 模块 / 标签 / 备注），作为仓库源码之外的业务背景。

    不再读取工作台笔记：业务规则与状态流转由项目 Wiki 自身生成覆盖。
    """
    lines = [f"项目：{project.title}"]
    if project.modules:
        lines.append(f"项目模块：{'、'.join(str(item) for item in project.modules[:20])}")
    if project.tags:
        lines.append(f"标签：{'、'.join(str(item) for item in project.tags[:10])}")
    if project.note:
        lines.append("项目说明：" + " ".join(project.note.split())[:1000])
    text = "\n".join(lines)
    if len(text) > MAX_WIKI_CONTEXT_CHARS:
        text = text[:MAX_WIKI_CONTEXT_CHARS].rstrip() + "\n…（已截断）"
    return text


async def _inventory(
    client: AiClient, snapshot: repo_scan.RepoSnapshot, workspace_context: str = ""
) -> dict[str, Any]:
    background = (
        f"工作台业务背景（辅助参考，与源码冲突时以源码为准）：\n{workspace_context}\n\n"
        if workspace_context
        else ""
    )
    ops = repo_scan.ops_excerpts(snapshot.excerpts)
    general = {path: text for path, text in snapshot.excerpts.items() if path not in ops}
    ops_context = repo_scan.context_text(ops, 120_000)
    general_context = repo_scan.context_text(general, 70_000)
    outline_context = repo_scan.outlines_text(snapshot.outlines, 60_000)
    outlines_block = (
        f"文件结构摘要（类、函数、路由动作，预算有限时用来补全业务域与流程）：\n"
        f"{outline_context}\n\n"
        if outline_context
        else ""
    )
    user = (
        f"技术栈线索：{', '.join(snapshot.stack_hints) or '未知'}\n"
        f"{background}"
        f"仓库文件（前 400 个）：\n{repo_scan.tree_text(snapshot.files)}\n\n"
        f"{outlines_block}"
        f"定时任务/通知/调度相关关键文件源码（必须从中读取真实时间、触发条件、失败与幂等处理）：\n{ops_context}\n\n"
        f"其他关键文件源码：\n{general_context}\n"
    )
    inventory = await _ask_json(client, INVENTORY_SYSTEM, user)
    logger.info(
        "仓库结构识别：keys=%s modules=%s flows=%s",
        list(inventory.keys())[:8],
        len(inventory.get("modules") or []) if isinstance(inventory.get("modules"), list) else "?",
        len(inventory.get("flows") or []) if isinstance(inventory.get("flows"), list) else "?",
    )
    if not inventory.get("modules"):
        logger.info("结构识别原文：%s", json.dumps(inventory, ensure_ascii=False)[:800])
    return inventory


OBSOLETE_PREFIXES = (
    "module-",
    "doc-module-",
    "domain-",
    "doc-domain-",
    "state-",
    "doc-state-",
    "flow-",
    "doc-flow-",
)


async def _cleanup_pages(session: AsyncSession, owner: str, project: str, planned: set[str]) -> int:
    """整套重生成成功后，删掉不再产出的页面（旧模块页、已删除的业务域等）。"""
    rows = list(
        await session.scalars(
            select(ProjectWiki).where(ProjectWiki.owner == owner, ProjectWiki.project == project)
        )
    )
    removed = 0
    for page in rows:
        if page.slug in planned or page.slug in ("overview", "doc-overview"):
            continue
        if page.slug != "doc-ops" and not page.slug.startswith(OBSOLETE_PREFIXES):
            continue
        await session.delete(page)
        removed += 1
    if removed:
        await session.commit()
    return removed


def _filter_scope(pages: list[PageSpec], scope: str) -> list[PageSpec]:
    if scope == "flows":
        return [
            p for p in pages if p.format == "diagram" and p.diagram_type in ("workflow", "sequence")
        ]
    if scope == "docs":
        return [p for p in pages if p.format == "doc"]
    if scope == "overview":
        return [p for p in pages if p.slug in ("overview", "doc-overview")]
    if scope == "states":
        return [p for p in pages if p.format == "diagram" and p.diagram_type == "lifecycle"]
    if scope == "diagrams":
        return [p for p in pages if p.format == "diagram"]
    return pages


def _domain_files(snapshot: repo_scan.RepoSnapshot, paths: list[str]) -> dict[str, str]:
    return repo_scan.files_under(snapshot, paths) or snapshot.excerpts


def _best_domain(value: str, names: set[str]) -> str | None:
    if not value or not names:
        return None
    if value in names:
        return value
    scored = [
        (
            SequenceMatcher(None, value, name).ratio()
            + (0.15 if (name in value or value in name) else 0),
            name,
        )
        for name in names
    ]
    score, name = max(scored)
    return name if score >= 0.5 else None


def _plan(
    inventory: dict[str, Any],
    snapshot: repo_scan.RepoSnapshot,
    known_domains: list[str] | None = None,
) -> list[PageSpec]:
    pages: list[PageSpec] = [
        PageSpec(
            slug="overview",
            title="总览：业务能力与系统入口",
            kind="overview",
            diagram_type="architecture",
            module=None,
            instruction=(
                "画后端架构总览（参考：15-22 个组件、18-28 条连线、4 张详细卡片）："
                "四列分别放接入与调度、后端核心业务域、数据与中间件、外部系统；"
                "组件要覆盖全部业务域和外部集成，sublabel 写技术栈/职责，卡片写清接入、业务域、异步调度、存储集成。"
            ),
            files=snapshot.excerpts,
        ),
        PageSpec(
            slug="doc-overview",
            title="概览：系统说明",
            kind="overview",
            diagram_type="",
            module=None,
            instruction=(
                "写整个系统的说明：解决的业务问题、用户角色、业务域划分、"
                "端到端主流程、数据与外部依赖、通知与定时任务的整体情况。"
            ),
            files=snapshot.excerpts,
            format="doc",
        ),
    ]

    domains = [item for item in inventory.get("domains") or [] if isinstance(item, dict)]
    domains_by_name = {
        str(item.get("name") or "").strip(): item
        for item in domains
        if str(item.get("name") or "").strip()
    }

    def domain_file_map(names: set[str]) -> dict[str, str]:
        paths: list[str] = []
        for name in names:
            domain = domains_by_name.get(name)
            if domain is None:
                continue
            paths.extend(
                str(path).strip()
                for path in (domain.get("paths") or [])
                if str(path).strip()
            )
        if not paths:
            return snapshot.excerpts
        return _domain_files(snapshot, paths) or snapshot.excerpts

    inventory_names = {
        str(item.get("name") or "").strip()
        for item in domains
        if str(item.get("name") or "").strip()
    }
    # 归属键以本次 inventory 的业务域名为准；只有 inventory 缺域名时才回落到已有的旧名，
    # 否则新域名（文档）和旧域名（流程图 module）会错开，前端把图和说明拆成两个主题。
    target_names = inventory_names or {
        name.strip() for name in (known_domains or []) if name.strip()
    }

    def domain_of(
        item: dict[str, Any], keys: tuple[str, ...] = ("domain", "domains")
    ) -> str | None:
        values: list[str] = []
        for key in keys:
            raw = item.get(key)
            if isinstance(raw, list):
                values.extend(str(entry).strip() for entry in raw if str(entry).strip())
            elif raw:
                values.append(str(raw).strip())
        for value in values:
            matched = _best_domain(value, target_names)
            if matched:
                return matched
        label = str(item.get("name") or "")
        hits = [name for name in target_names if name and name in label]
        return max(hits, key=len) if hits else None

    flows = [item for item in inventory.get("flows") or [] if isinstance(item, dict)]
    machines = [item for item in inventory.get("stateMachines") or [] if isinstance(item, dict)]
    flow_entries: list[tuple[int, dict[str, Any], str, str | None, str]] = []
    for index, flow in enumerate(flows, start=1):
        name = str(flow.get("name") or f"业务流程{index}").strip() or f"业务流程{index}"
        scope = str(flow.get("scope") or "overall").strip().lower()
        flow_entries.append((index, flow, name, domain_of(flow), scope))
    machine_entries: list[tuple[int, dict[str, Any], str, str | None]] = []
    for index, machine in enumerate(machines, start=1):
        name = str(machine.get("name") or f"状态流转{index}").strip() or f"状态流转{index}"
        machine_entries.append((index, machine, name, domain_of(machine)))

    forest_limit = max(1, get_settings().wiki_max_domains)
    for index, domain in enumerate(domains[:forest_limit], start=1):
        name = str(domain.get("name") or f"业务域{index}").strip() or f"业务域{index}"
        paths = [str(item) for item in (domain.get("paths") or []) if str(item).strip()]
        files = _domain_files(snapshot, paths)
        detail = json.dumps(domain, ensure_ascii=False)[:3000]
        related_flows = [fname for _, _, fname, module, _ in flow_entries if module == name]
        related_states = [mname for _, _, mname, module in machine_entries if module == name]
        pages.append(
            PageSpec(
                slug=f"doc-domain-{index}",
                title=name,
                kind="domain",
                diagram_type="",
                module=name[:32],
                instruction=(
                    f"写业务域「{name}」的文档。业务域标识固定为「{name}」，不要改名或加后缀。"
                    f"业务域资料：{detail}。"
                    "重点写：功能与角色、业务流程（整体流程主干、角色动作与全部变体分支）、业务规则、"
                    "状态与流转、接口入口、数据表、这个业务域涉及的通知与定时任务。"
                    "通知与定时任务用标准 Markdown 表格呈现（通知表列：通知事件/渠道/触发时机/收件人/失败处理；"
                    "定时任务表列：任务/频率时间/做什么/失败处理/幂等防重），不要堆成项目符号长句；没有证据写「未发现」/「未确认」。"
                    f"本业务域关联的流程图：{'、'.join(related_flows) or '无'}；"
                    f"状态流转图：{'、'.join(related_states) or '无'}。"
                    f"全局通知与定时任务（只挑与本业务域相关的）："
                    f"{json.dumps({'notifications': inventory.get('notifications') or [], 'jobs': inventory.get('jobs') or []}, ensure_ascii=False)[:5000]}"
                ),
                files=files,
                format="doc",
            )
        )

    for index, flow, name, flow_module, scope in flow_entries:
        steps = [str(item) for item in (flow.get("steps") or []) if str(item).strip()]
        branches = [str(item) for item in (flow.get("branches") or []) if str(item).strip()]
        variants = [str(item) for item in (flow.get("variants") or []) if str(item).strip()]
        related = {
            str(entry).strip()
            for entry in (flow.get("domains") or []) + [flow.get("domain") or ""]
            if str(entry).strip()
        }
        links: list[str] = []
        for domain in domains:
            dname = str(domain.get("name") or "").strip()
            if dname and (
                dname in related or dname in name or (flow_module and dname == flow_module)
            ):
                for link in domain.get("links") or []:
                    text = str(link).strip()
                    if text and text not in links:
                        links.append(text)
        links = links[:8]
        flow_domains = {
            str(value).strip()
            for value in [
                *(flow.get("domains") or []),
                flow.get("domain") or "",
                flow_module or "",
            ]
            if str(value).strip()
        }
        scope_text = (
            "流程范围：整体流程——必须画出共享主干，并把主对象的全部变体（见 variants）"
            "用分叉边分别画出特有环节后在共同结果汇合，禁止只画其中一种变体。"
            if scope != "variant"
            else "流程范围：变体补充流程——聚焦该变体特有环节，同时交代从整体流程哪里分叉、在哪里汇合。"
        )
        pages.append(
            PageSpec(
                slug=f"flow-{index}",
                title=f"流程：{name}",
                kind="flow",
                diagram_type="workflow",
                module=flow_module[:32] if flow_module else None,
                instruction=(
                    f"画业务流程「{name}」"
                    + (f"（归属业务域：{flow_module}）" if flow_module else "")
                    + f"，触发方式：{flow.get('trigger') or '未知'}。{scope_text}"
                    f"业务步骤：{' → '.join(steps) or '从源码推断'}。"
                    f"可选/条件分支：{'；'.join(branches) or '从源码关联关系推断'}。"
                    f"主对象变体（每种变体都要画分支路径，不能只画一种）：{'；'.join(variants) or '检查主对象的类型/方式字段并画出全部变体'}。"
                    f"相关业务对象关联（凡是与本流程对象相关的可选环节，如审批/结算/评价/回执，必须画成分支节点）：{'；'.join(links) or '无'}。"
                    "做成详细泳道图（14-22 个节点、4-6 条泳道、3-5 个阶段、mainPath 6-10 步）："
                    "参与角色要列全（管理端、业务参与人/申请人、审批/处理人、系统/通知渠道），"
                    "参与人侧动作（查看、创建、暂存、提交、撤回、查看结果、重试/复议）与状态变化时机"
                    "（发布可见、开始/截止时间到、超时自动关闭、处理完成、结果通知）必须有节点和带条件的边；"
                    "主干之外，通知/提醒、关联的审批/结算/评价/回执环节、异常/取消/退回、结果结算都要有节点或分支边，"
                    "不得只画管理端创建/发布/结束或漏掉可选环节；卡片写清规则、触发条件与异常处理。"
                ),
                files=domain_file_map(flow_domains),
            )
        )

    for index, machine, name, machine_module in machine_entries:
        machine_detail = json.dumps(machine, ensure_ascii=False)[:2000]
        pages.append(
            PageSpec(
                slug=f"state-{index}",
                title=f"状态：{name}",
                kind="state",
                diagram_type="lifecycle",
                module=machine_module[:32] if machine_module else None,
                instruction=(
                    f"画「{name}」的状态流转"
                    + (f"（归属业务域：{machine_module}）" if machine_module else "")
                    + f"。状态机定义：{machine_detail}。"
                    "只使用源码里真实存在的状态值和迁移；主干 3-6 个状态，分支和失败状态放旁边。"
                    "若对象涉及参与人提交/申请/处理交互，必须覆盖参与人动作（创建、暂存、提交、撤回、重新提交、查看结果）"
                    "与处理方动作（自动校验、受理、人工审核、审批、发布结果）及触发时机，"
                    "并体现多个关联状态字段（如 审批状态 / 支付状态 / 完成状态）；"
                    "卡片写清状态变化的时间条件与状态联动规则。"
                ),
                files=domain_file_map({machine_module} if machine_module else set()),
            )
        )

    notifications = inventory.get("notifications") or []
    jobs = inventory.get("jobs") or []
    if notifications or jobs:
        payload = json.dumps({"notifications": notifications, "jobs": jobs}, ensure_ascii=False)[
            :8000
        ]
        pages.append(
            PageSpec(
                slug="doc-ops",
                title="通知与定时任务",
                kind="domain",
                diagram_type="",
                module=None,
                instruction=(
                    "写通知与定时任务说明，必须用标准 Markdown 管道表格，不要写成项目符号列表或一段话：\n"
                    "通知表列：| 通知事件 | 渠道 | 触发时机 | 收件人 | 失败处理 |；\n"
                    "定时任务表列：| 任务 | 频率/时间 | 做什么 | 失败处理 | 幂等/防重 |。\n"
                    "两类都有就分成两张表，小标题用 ### 通知 / ### 定时任务；没有的一类写「未发现」。"
                    "先读下面的定时任务/通知源码，从 CELERY_BEAT_SCHEDULE、tasks、reminders、notify 中取"
                    "真实执行时间（crontab 如每日 01:20、每月 25 日 09:00、每 30 分钟）、失败处理（重试策略/异常处理）"
                    "与幂等（去重键、状态检查、事务等）；源码已明确写出的字段必须写具体值，不要照抄资料里的「未确认」；"
                    "只有源码片段确实没有的才写「未确认」。表格前后留空行，单元格内不要换行。"
                    f"资料（与源码冲突时以源码为准）：{payload}。"
                ),
                files=repo_scan.ops_excerpts(snapshot.excerpts) or snapshot.excerpts,
                format="doc",
            )
        )
    return pages


def _page_user_prompt(
    spec: PageSpec,
    inventory: dict[str, Any],
    snapshot: repo_scan.RepoSnapshot,
    workspace_context: str = "",
) -> str:
    inventory_text = json.dumps(inventory, ensure_ascii=False)[:20000]
    counted = {path: snapshot.excerpts[path] for path in spec.files if path in snapshot.excerpts}
    outline_source = {
        path: snapshot.outlines[path] for path in spec.files if path in snapshot.outlines
    }
    if not outline_source:
        outline_source = snapshot.outlines
    outline_context = repo_scan.outlines_text(outline_source, 45_000)
    outline_block = (
        f"文件结构摘要（类、函数、路由动作）：\n{outline_context}\n\n"
        if outline_context
        else ""
    )
    context_limit = 130_000 if spec.slug == "doc-ops" else 120_000
    context = repo_scan.context_text(counted, context_limit)
    background = (
        f"工作台业务背景（辅助参考，与源码冲突时以源码为准）：\n{workspace_context}\n"
        if workspace_context
        else ""
    )
    return (
        f"技术栈：{', '.join(snapshot.stack_hints) or '未知'}\n"
        f"{background}"
        f"模块清单：{inventory_text}\n"
        f"页面要求：{spec.instruction}\n\n"
        f"{outline_block}"
        f"可用文件（行号范围以片段中的行号为准）：\n{_files_with_counts(snapshot, counted)}\n\n"
        f"源码片段：\n{context}\n"
    )


async def _repair(
    client: AiClient, system: str, candidate: dict[str, Any], errors: str
) -> dict[str, Any]:
    user = REPAIR_SUFFIX + errors[-4000:]
    content = await _chat(
        client,
        [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(candidate, ensure_ascii=False)},
            {"role": "user", "content": user},
        ],
        temperature=0,
    )
    return _extract_json(content)


async def _render_doc(
    client: AiClient,
    spec: PageSpec,
    inventory: dict[str, Any],
    snapshot: repo_scan.RepoSnapshot,
    workspace_context: str = "",
) -> tuple[str, str]:
    content = await client.chat(
        [
            {"role": "system", "content": DOC_SYSTEM},
            {
                "role": "user",
                "content": _page_user_prompt(spec, inventory, snapshot, workspace_context),
            },
        ],
        temperature=0.2,
    )
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    summary = ""
    for line in text.splitlines():
        if line.startswith(">"):
            summary = line.lstrip("> ").strip()[:1000]
            break
    if not text.startswith("#"):
        text = f"# {spec.title}" + chr(10) + chr(10) + text
    return doc_html(spec.title, text), summary


EDGE_CROSS_RE = re.compile(
    r'connections\[\d+\]\s+"([^"]+)"\s*->\s*"([^"]+)"\s+crosses component "([^"]+)"'
)
EDGE_CROSS_ALT_RE = re.compile(
    r'Connection\s+"([^"]+)\s*->\s*([^"]+)"[^\n]*?crosses component "([^"]+)"'
)
LABEL_OVERLAP_RE = re.compile(r'Label\s+"([^"]+)"\s+overlaps component "([^"]+)"')


def _extract_error_text(output: str) -> str:
    """archify --json 的 stdout 里引号是转义的，先解析出可读的错误文本。"""
    start = output.find("{")
    if start >= 0:
        try:
            data = json.loads(output[start:])
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            parts: list[str] = []
            if isinstance(data.get("error"), str):
                parts.append(data["error"])
            for item in data.get("diagnostics") or []:
                if isinstance(item, dict) and item.get("message"):
                    parts.append(str(item["message"]))
            if parts:
                return chr(10).join(parts)
    return output


def _auto_fix(payload: dict[str, Any], error_text: str) -> bool:
    """按 archify 的诊断做确定性布局修正：扩画布、绕开压节点、挪标签。

    返回是否有改动；改完由调用方重跑 validate。
    """
    error_text = _extract_error_text(error_text)
    changed = False
    meta = payload.setdefault("meta", {})
    if "outside the viewBox" in error_text or "outside viewBox" in error_text:
        box = meta.get("viewBox") or [1100, 800]
        meta["viewBox"] = [float(box[0]) + 200, float(box[1]) + 160]
        changed = True

    if payload.get("diagram_type") == "architecture":
        components = {
            item.get("id"): item
            for item in payload.get("components") or []
            if isinstance(item, dict)
        }
        edges = [item for item in payload.get("connections") or [] if isinstance(item, dict)]
        hits = set(EDGE_CROSS_RE.findall(error_text)) | set(EDGE_CROSS_ALT_RE.findall(error_text))
        corridors: dict[tuple[int, int], int] = {}
        xs = sorted(
            {float(c["pos"][0]) for c in components.values() if isinstance(c.get("pos"), list)}
        )

        def col_of(node: dict[str, Any]) -> int:
            try:
                x = float(node["pos"][0])
            except (KeyError, TypeError, ValueError, IndexError):
                return 0
            return min(range(len(xs)), key=lambda i: abs(xs[i] - x)) if xs else 0

        for source, target, _obstacle in hits:
            edge = next(
                (e for e in edges if e.get("from") == source and e.get("to") == target),
                None,
            )
            if edge is None:
                continue
            a = components.get(source)
            b = components.get(target)
            if not a or not b:
                continue
            acol, bcol = col_of(a), col_of(b)
            # 跨列连线没有干净的通道可走，留给模型修
            if abs(acol - bcol) != 1:
                continue
            ax, ay = a["pos"]
            bx, by = b["pos"]
            aw, ah = a["size"]
            bw, bh = b["size"]
            if ax <= bx:
                key = (int(ax), int(bx))
                slot = corridors.get(key, 0)
                corridors[key] = slot + 1
                gap_start = ax + aw
                gap_end = bx
                gx = gap_start + (gap_end - gap_start) * (0.25 + 0.5 * ((slot % 5) / 5))
                edge["fromSide"] = "right"
                edge["toSide"] = "left"
            else:
                key = (int(bx), int(ax))
                slot = corridors.get(key, 0)
                corridors[key] = slot + 1
                gap_start = bx + bw
                gap_end = ax
                gx = gap_start + (gap_end - gap_start) * (0.25 + 0.5 * ((slot % 5) / 5))
                edge["fromSide"] = "left"
                edge["toSide"] = "right"
            edge["route"] = "orthogonal-v"
            edge["via"] = [[gx, ay + ah / 2], [gx, by + bh / 2]]
            changed = True

    if payload.get("diagram_type") == "architecture":
        # 标签压节点：把标签收进卡片，保证可读性
        overlaps = LABEL_OVERLAP_RE.findall(error_text)
        dropped_labels: list[str] = []
        for label, _component in overlaps:
            edge = next(
                (e for e in payload.get("connections") or [] if e.get("label") == label),
                None,
            )
            if edge is None:
                continue
            dropped_labels.append(str(edge.pop("label")))
            changed = True
        if dropped_labels:
            cards = payload.setdefault("cards", [])
            cards.append({"dot": "slate", "title": "连线说明", "items": dropped_labels[:6]})

    if payload.get("diagram_type") == "workflow":
        edges = [item for item in payload.get("edges") or [] if isinstance(item, dict)]
        overlaps = LABEL_OVERLAP_RE.findall(error_text)
        dropped: list[str] = []
        for label, _component in overlaps:
            edge = next((e for e in edges if e.get("label") == label), None)
            if edge is None or "label" not in edge:
                continue
            dropped.append(str(edge.pop("label")))
            changed = True
        if dropped:
            cards = payload.setdefault("cards", [])
            cards.append({"dot": "slate", "title": "补充说明", "items": dropped[:6]})
        hits = set(EDGE_CROSS_RE.findall(error_text)) | set(EDGE_CROSS_ALT_RE.findall(error_text))
        if hits:
            # 工作流节点按列排，去掉边上的强制路由，交给渲染器重新规划
            for edge in edges:
                for key in ("via", "fromSide", "toSide", "route"):
                    if key in edge:
                        edge.pop(key)
                        changed = True

    if payload.get("diagram_type") == "lifecycle" and "px wide" in error_text:
        # 状态卡片带 sublabel 时最小可读字号降到 9px，横向预算从 1550px 收紧到 1395px；
        # 把 sublabel 收进卡片可保住说明文字，同时放宽宽度预算。
        details: list[str] = []
        for state in payload.get("states") or []:
            if not isinstance(state, dict):
                continue
            sublabel = str(state.pop("sublabel", "") or "").strip()
            if not sublabel:
                continue
            label = str(state.get("label") or state.get("id") or "").strip()
            details.append(f"{label}：{sublabel}" if label else sublabel)
        if details:
            cards = payload.setdefault("cards", [])
            cards.append({"dot": "slate", "title": "状态说明", "items": details})
            changed = True
    return changed


async def _render(
    client: AiClient,
    spec: PageSpec,
    system: str,
    graph: dict[str, Any],
    snapshot: repo_scan.RepoSnapshot,
    workdir: Path,
    repo_root: Path | None,
    evidence: bool,
) -> tuple[str, dict[str, Any]]:
    candidate = graph
    last_error = ""
    attempts = 5 if spec.diagram_type in ("architecture", "workflow") else 3
    for attempt in range(attempts):
        if spec.diagram_type == "architecture":
            payload = sanitize_architecture(spec, candidate, snapshot)
        elif spec.diagram_type == "workflow":
            payload = sanitize_workflow(spec, candidate, snapshot)
        elif spec.diagram_type == "lifecycle":
            payload = build_lifecycle(spec, candidate, snapshot, evidence)
        else:
            payload = build_sequence(spec, candidate, snapshot, evidence)
        candidate_path = workdir / f"{spec.slug}-candidate-{attempt + 1}.json"
        output_path = workdir / f"{spec.slug}-{attempt + 1}.html"
        candidate_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        common = ["--quality", "standard"]
        if repo_root is not None:
            common += ["--repo-root", str(repo_root)]
        code, output = await asyncio.to_thread(
            _run_archify,
            [
                "validate",
                spec.diagram_type,
                str(candidate_path),
                *common,
                "--json",
            ],
            workdir,
        )
        # 先用确定性规则消化布局类错误，避免为一个坐标问题再问一次模型
        for _fix_round in range(4):
            if code == 0:
                break
            if not _auto_fix(payload, output):
                break
            candidate_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            code, output = await asyncio.to_thread(
                _run_archify,
                [
                    "validate",
                    spec.diagram_type,
                    str(candidate_path),
                    *common,
                    "--json",
                ],
                workdir,
            )
        if code != 0:
            last_error = output
            if attempt < attempts - 1:
                candidate = await _repair(client, system, candidate, output)
            continue
        code, output = await asyncio.to_thread(
            _run_archify,
            [
                "finalize",
                spec.diagram_type,
                str(candidate_path),
                str(output_path),
                *common,
                "--json",
            ],
            workdir,
        )
        if code == 0 and output_path.is_file():
            return output_path.read_text(encoding="utf-8"), payload
        last_error = output
        if attempt < attempts - 1:
            candidate = await _repair(client, system, candidate, output)
    raise ApiError(502, "ARCHIFY_FAILED", f"archify 校验未通过：{last_error[-600:]}")


INCREMENTAL_MAX_FILES = 60


async def status(
    session: AsyncSession,
    owner: str,
    project_name: str,
    repo_id: str | None,
) -> dict[str, Any]:
    """比较仓库当前 HEAD 与 Wiki 已生成的版本，用于前端提示是否有代码更新。"""
    project = await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == project_name)
    )
    if project is None:
        raise ApiError.not_found()
    repo = pick_repo(project, repo_id)
    repo_key = str(repo.get("id") or "")
    try:
        root = repo_scan.resolve_repo_dir(repo.get("localPath") or "")
    except ValueError as error:
        raise ApiError.bad_request(str(error)) from error

    pages = list(
        await session.scalars(
            select(ProjectWiki).where(
                ProjectWiki.owner == owner, ProjectWiki.project == project_name
            )
        )
    )
    repo_pages = [page for page in pages if (page.repo or "") == repo_key]
    if not repo_pages:
        repo_pages = [page for page in pages if not page.repo]
    state = await wiki.get_state(session, owner, project_name, repo_key)
    has_pages = bool(repo_pages)
    baseline = ""
    if state is not None and state.revision:
        baseline = state.revision
    else:
        latest = max(
            repo_pages,
            key=lambda page: page.generated_at.isoformat() if page.generated_at else "",
            default=None,
        )
        if latest is not None and latest.revision:
            baseline = latest.revision

    git = repo_scan.is_git_repo(root)
    current = repo_scan.current_revision(root) if git else ""
    dirty = repo_scan.working_tree_dirty(root) if git else False
    current_short = current[:12]
    baseline_short = baseline[:12]
    changed_files: list[str] = []
    changed_count = 0

    if not has_pages:
        reason, stale = "no_pages", True
    elif not git or not current_short:
        reason, stale = "not_git", True
    elif not baseline_short:
        reason, stale = "no_baseline", True
    elif baseline_short == current_short:
        reason, stale = "up_to_date", False
    else:
        files = repo_scan.diff_changed_files(root, baseline, "HEAD")
        if files is None:
            reason, stale = "diff_unavailable", True
        else:
            changed_count = len(files)
            changed_files = files[:200]
            reason, stale = "stale", True

    return {
        "project": project_name,
        "repo": repo_key,
        "current_revision": current_short or None,
        "wiki_revision": baseline_short or None,
        "stale": stale,
        "dirty": dirty,
        "changed_files": changed_files,
        "changed_count": changed_count,
        "reason": reason,
        "has_pages": has_pages,
        "page_count": len(repo_pages),
    }


def affected_domains(
    changed_files: list[str], inventory: dict[str, Any]
) -> tuple[set[str], list[str]]:
    """把变更文件映射到已保存的业务域；返回 (命中的业务域名, 未命中的文件)。"""
    domains = [item for item in inventory.get("domains") or [] if isinstance(item, dict)]
    normalized: list[tuple[str, list[str]]] = []
    for domain in domains:
        name = str(domain.get("name") or "").strip()
        if not name:
            continue
        paths = [
            str(item).strip().strip("/").lower()
            for item in (domain.get("paths") or [])
            if str(item).strip()
        ]
        normalized.append((name[:32], paths))
    affected: set[str] = set()
    unmatched: list[str] = []
    for rel in changed_files:
        low = rel.strip().strip("/").lower()
        matched = next(
            (
                name
                for name, paths in normalized
                if any(low == prefix or low.startswith(prefix + "/") for prefix in paths)
            ),
            None,
        )
        if matched:
            affected.add(matched)
        else:
            unmatched.append(rel)
    return affected, unmatched


def _related_names(item: dict[str, Any]) -> set[str]:
    raw_values: list[str] = []
    for key in ("domain", "domains"):
        raw = item.get(key)
        if isinstance(raw, list):
            raw_values.extend(str(entry).strip() for entry in raw if str(entry).strip())
        elif raw:
            raw_values.append(str(raw).strip())
    return {value[:32] for value in raw_values if value}


def select_incremental_pages(
    pages: list[PageSpec], inventory: dict[str, Any], affected: set[str]
) -> list[PageSpec]:
    """按受影响的业务域挑出需要重建的页面（业务域文档 + 关联流程/状态图）。"""
    domains = [item for item in inventory.get("domains") or [] if isinstance(item, dict)]
    flows = [item for item in inventory.get("flows") or [] if isinstance(item, dict)]
    machines = [
        item for item in inventory.get("stateMachines") or [] if isinstance(item, dict)
    ]
    selected: list[PageSpec] = []
    for spec in pages:
        domain_match = re.match(r"^doc-domain-(\d+)$", spec.slug)
        if domain_match:
            index = int(domain_match.group(1)) - 1
            if 0 <= index < len(domains):
                name = str(domains[index].get("name") or "").strip()[:32]
                if name in affected:
                    selected.append(spec)
            continue
        flow_match = re.match(r"^flow-(\d+)$", spec.slug)
        if flow_match:
            index = int(flow_match.group(1)) - 1
            if 0 <= index < len(flows):
                related = _related_names(flows[index])
                if not related or related & affected:
                    selected.append(spec)
            continue
        state_match = re.match(r"^state-(\d+)$", spec.slug)
        if state_match:
            index = int(state_match.group(1)) - 1
            if 0 <= index < len(machines):
                related = _related_names(machines[index])
                if not related or related & affected:
                    selected.append(spec)
            continue
    return selected


async def _prepare_snapshot(
    root: Path, workdir: Path
) -> tuple[repo_scan.RepoSnapshot, Path | None, Callable[[], None]]:
    """工作区脏时从 HEAD 拉一个干净 worktree，保证 sources 能对上提交。"""
    snapshot = repo_scan.collect(root)
    if not snapshot.dirty or not (root / ".git").exists():
        return snapshot, (root if snapshot.revision else None), lambda: None

    clean = workdir / "repo-head"
    git = find_executable("git", get_settings().git_binary)
    if not git:
        return snapshot, None, lambda: None
    try:
        subprocess.run(
            [git, "-C", str(root), "worktree", "add", "--detach", str(clean), "HEAD"],
            capture_output=True,
            timeout=60,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return snapshot, None, lambda: None

    def cleanup() -> None:
        subprocess.run(
            [git, "-C", str(root), "worktree", "remove", "--force", str(clean)],
            capture_output=True,
            timeout=60,
        )

    return repo_scan.collect(clean), clean, cleanup


async def generate(
    session: AsyncSession,
    owner: str,
    project_name: str,
    repo_id: str | None,
    client: AiClient,
    progress: Callable[[str, int, int, str | None], None],
    workdir_root: Path,
    scope: str = "all",
    mode: str = "full",
    resume_after: datetime | None = None,
    retry_pages: list[dict[str, Any]] | None = None,
    retry_inventory: dict[str, Any] | None = None,
    capture: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    project = await session.scalar(
        select(Project).where(Project.owner == owner, Project.name == project_name)
    )
    if project is None:
        raise ApiError.not_found()
    workspace_context = await _project_workspace_context(session, owner, project)
    repo = pick_repo(project, repo_id)
    try:
        root = repo_scan.resolve_repo_dir(repo.get("localPath") or "")
    except ValueError as error:
        raise ApiError.bad_request(str(error)) from error
    if not client.configured:
        raise ApiError(503, "AI_UNAVAILABLE", "请先在设置里配置 AI 接口（Base URL、模型、API Key）")
    # 详细架构/流程 JSON 生成时间较长，放大单次请求超时
    client.timeout = max(float(getattr(client, "timeout", 120) or 120), 300)

    workdir = workdir_root.resolve()
    workdir.mkdir(parents=True, exist_ok=True)

    progress("扫描仓库", 0, 0, None)
    snapshot, repo_root, cleanup = await _prepare_snapshot(root, workdir)
    evidence = get_settings().wiki_repo_evidence
    # 没有 repository 元数据时不能开证据校验，否则 archify 直接拒绝
    if not evidence or _repository_meta(snapshot) is None:
        repo_root = None
    repo_key = str(repo.get("id") or "")
    try:
        known_domains = list(
            await session.scalars(
                select(ProjectWiki.module).where(
                    ProjectWiki.owner == owner,
                    ProjectWiki.project == project.name,
                    ProjectWiki.kind == "domain",
                    ProjectWiki.module.is_not(None),
                )
            )
        )
        requested_incremental = mode == "incremental"
        incremental = False
        inventory: dict[str, Any] = {}
        pages: list[PageSpec] = []
        all_planned: list[PageSpec] | None = None
        if retry_pages:
            progress("规划重试页面", 0, 0, None)
            inventory = retry_inventory if isinstance(retry_inventory, dict) else {}
            if not inventory:
                inventory = await _inventory(client, snapshot, workspace_context)
            all_planned = _plan(inventory, snapshot, known_domains)
            wanted = {
                str(item.get("slug") or ""): str(item.get("title") or "")
                for item in retry_pages
                if isinstance(item, dict) and str(item.get("slug") or "")
            }
            matched: set[str] = set()
            for spec in all_planned:
                title = wanted.get(spec.slug)
                if title is None:
                    continue
                if not title or spec.title == title:
                    pages.append(spec)
                    matched.add(spec.slug)
            # 旧任务没存下 inventory 时会重新规划，页序可能轻微变化；标题唯一时按原标题对齐回原 slug
            for slug, title in wanted.items():
                if slug in matched or not title:
                    continue
                found = [spec for spec in all_planned if spec.title == title]
                if len(found) == 1:
                    pages.append(replace(found[0], slug=slug))
                    matched.add(slug)
            missing = [slug for slug in wanted if slug not in matched]
            if missing:
                names = "、".join(wanted[slug] or slug for slug in missing)
                raise ApiError(
                    502,
                    "RETRY_PLAN_MISMATCH",
                    f"当前代码规划里找不到失败页面：{names}，请改用全量生成",
                )
            requested_incremental = False
        elif requested_incremental:
            state = await wiki.get_state(session, owner, project.name, repo_key)
            if state is not None and state.revision and snapshot.revision:
                if state.revision[:12] == snapshot.revision[:12]:
                    await wiki.save_state(
                        session,
                        owner,
                        project.name,
                        repo_key,
                        snapshot.revision,
                        state.inventory or {},
                    )
                    progress("无需更新", 0, 0, None)
                    return []
                changed = repo_scan.diff_changed_files(root, state.revision, snapshot.revision)
                if changed is not None and not changed:
                    await wiki.save_state(
                        session,
                        owner,
                        project.name,
                        repo_key,
                        snapshot.revision,
                        state.inventory or {},
                    )
                    progress("无需更新", 0, 0, None)
                    return []
                if changed is not None and len(changed) <= INCREMENTAL_MAX_FILES:
                    stored_inventory = state.inventory if isinstance(state.inventory, dict) else {}
                    affected, unmatched = affected_domains(changed, stored_inventory)
                    if affected and not unmatched:
                        planned = _plan(stored_inventory, snapshot, known_domains)
                        pages = select_incremental_pages(planned, stored_inventory, affected)
                        if pages:
                            inventory = stored_inventory
                            incremental = True
        if retry_pages:
            progress(f"重试 {len(pages)} 页", 0, len(pages), None)
        elif incremental:
            progress(f"增量更新 {len(pages)} 页", 0, len(pages), None)
        else:
            effective_scope = "all" if requested_incremental else scope
            progress("规划业务域", 0, 0, None)
            inventory = await _inventory(client, snapshot, workspace_context)
            pages = _filter_scope(_plan(inventory, snapshot, known_domains), effective_scope)
        if capture is not None:
            capture["inventory"] = inventory
            capture["revision"] = snapshot.revision
        logger.info(
            "架构生成 %s/%s：模式=%s，模块 %d 个，页面 %d 个",
            owner,
            project.name,
            "incremental" if incremental else "full",
            len(inventory.get("domains") or []),
            len(pages),
        )
        total = len(pages)
        cutoff = None
        if resume_after is not None and not retry_pages:
            cutoff = (
                resume_after.replace(tzinfo=UTC)
                if resume_after.tzinfo is None
                else resume_after
            )
        existing_by_slug: dict[str, ProjectWiki] = {}
        if cutoff is not None and snapshot.revision:
            rows = list(
                await session.scalars(
                    select(ProjectWiki).where(
                        ProjectWiki.owner == owner,
                        ProjectWiki.project == project.name,
                    )
                )
            )
            existing_by_slug = {row.slug: row for row in rows}

        results: list[dict[str, Any] | None] = [None] * total
        completed = 0
        semaphore = asyncio.Semaphore(MAX_PARALLEL_PAGES)
        save_lock = asyncio.Lock()

        async def generate_page(index: int, spec: PageSpec) -> None:
            nonlocal completed
            existing = existing_by_slug.get(spec.slug)
            if existing is not None and snapshot.revision and cutoff is not None:
                saved_at = existing.updated_at
                if saved_at is not None and saved_at.tzinfo is None:
                    saved_at = saved_at.replace(tzinfo=UTC)
                if (
                    existing.revision == snapshot.revision[:12]
                    and saved_at is not None
                    and saved_at >= cutoff
                ):
                    results[index] = {
                        "slug": spec.slug,
                        "title": spec.title,
                        "status": "done",
                        "saved": existing.title,
                        "resumed": True,
                    }
                    completed += 1
                    progress(f"完成 {spec.title}", completed, total, spec.slug)
                    return
            async with semaphore:
                progress(f"生成 {spec.title}", completed, total, spec.slug)
                try:
                    graph: dict[str, Any] = {}
                    if spec.format == "doc":
                        html, summary = await _render_doc(
                            client, spec, inventory, snapshot, workspace_context
                        )
                    else:
                        user = _page_user_prompt(
                            spec, inventory, snapshot, workspace_context
                        )
                        system = {
                            "architecture": ARCH_SYSTEM,
                            "workflow": WORKFLOW_SYSTEM,
                            "lifecycle": LIFECYCLE_SYSTEM,
                            "sequence": SEQUENCE_SYSTEM,
                        }[spec.diagram_type]
                        graph = await _ask_json(client, system, user)
                        page_workdir = workdir / spec.slug
                        page_workdir.mkdir(parents=True, exist_ok=True)
                        html, payload = await _render(
                            client,
                            spec,
                            system,
                            graph,
                            snapshot,
                            page_workdir,
                            repo_root,
                            evidence,
                        )
                        summary = str(graph.get("summary") or "")
                    # AsyncSession 不能跨并发任务复用，保存串行化；生成与渲染仍并行
                    async with save_lock:
                        saved = await wiki.save_page(
                            session,
                            owner,
                            project.name,
                            spec.slug,
                            WikiPageUpsertRequest(
                                title=spec.title,
                                html=html,
                                kind=spec.kind,
                                module=spec.module,
                                summary=summary[:1000] or None,
                                repo=repo.get("id"),
                                revision=snapshot.revision[:12] or None,
                            ),
                        )
                    results[index] = {
                        "slug": spec.slug,
                        "title": spec.title,
                        "status": "done",
                        "saved": saved.title,
                    }
                except ApiError as error:
                    results[index] = {
                        "slug": spec.slug,
                        "title": spec.title,
                        "status": "failed",
                        "error": error.message if hasattr(error, "message") else str(error),
                    }
                except Exception as error:  # noqa: BLE001 单页失败不影响其他页
                    results[index] = {
                        "slug": spec.slug,
                        "title": spec.title,
                        "status": "failed",
                        "error": str(error)[:500],
                    }
                    logger.warning("架构页 %s 生成失败：%s", spec.slug, error)
                completed += 1
                progress(f"完成 {spec.title}", completed, total, spec.slug)

        await asyncio.gather(*(generate_page(index, spec) for index, spec in enumerate(pages)))
        ordered = [item for item in results if item is not None]
        failed = [r for r in ordered if r["status"] != "done"]
        complete_scope = incremental or (("all" if requested_incremental else scope) == "all")
        can_finalize = True
        if all_planned is not None:
            rows = list(
                await session.scalars(
                    select(ProjectWiki).where(
                        ProjectWiki.owner == owner,
                        ProjectWiki.project == project.name,
                    )
                )
            )
            by_slug = {row.slug: row for row in rows}
            # 重试页成功还不够：整套规划的标题都要对上当前已存页面，才清理旧页并记录基线
            can_finalize = all(
                spec.slug in by_slug and by_slug[spec.slug].title == spec.title
                for spec in all_planned
            )
        if complete_scope and not failed and can_finalize:
            planned_specs = all_planned if all_planned is not None else pages
            if not incremental:
                removed = await _cleanup_pages(
                    session, owner, project.name, {spec.slug for spec in planned_specs}
                )
                if removed:
                    logger.info("架构生成清理旧页面 %d 个", removed)
            if snapshot.revision:
                await wiki.save_state(
                    session,
                    owner,
                    project.name,
                    repo_key,
                    snapshot.revision,
                    inventory,
                )
        return ordered
    finally:
        cleanup()


def pick_repo(project: Project, repo_id: str | None) -> dict[str, Any]:
    repos = [
        item
        for item in (project.repos or [])
        if isinstance(item, dict) and (item.get("localPath") or "").strip()
    ]
    if not repos:
        raise ApiError.bad_request("项目没有配置本地仓库路径，请先编辑项目填写「本地文件夹」")
    wanted = (repo_id or "").strip()
    if wanted:
        for item in repos:
            if str(item.get("id")) == wanted:
                return item
        raise ApiError.bad_request("指定的仓库没有本地路径")
    return repos[0]
