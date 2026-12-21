"""项目架构 Wiki 的语义图构建与证据过滤（纯函数，不调用模型/网络）。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from app.core.config import get_settings
from app.core.errors import ApiError
from app.modules.wiki import repo_scan

TYPES = {"frontend", "backend", "database", "cloud", "security", "messagebus", "external"}
DOTS = ("cyan", "emerald", "violet", "amber", "rose", "orange", "slate")
ID_PATTERN = re.compile(r"[^a-zA-Z0-9_-]+")
MAX_MESSAGES = 40


@dataclass
class PageSpec:
    slug: str
    title: str
    kind: str
    diagram_type: str
    module: str | None
    instruction: str
    files: dict[str, str]
    format: str = "diagram"  # diagram | doc


def _sanitize_id(value: Any, fallback: str) -> str:
    text = ID_PATTERN.sub("-", str(value or "")).strip("-").lower()
    if not text or not text[0].isalpha():
        text = fallback
    return text[:48]


def _source_list(
    raw: Any, snapshot: repo_scan.RepoSnapshot, max_items: int = 3
) -> list[dict[str, Any]]:
    """只保留能对上的文件和行号；对不上就丢弃，避免 archify 证据校验失败。"""
    limits = snapshot.line_counts
    items: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, dict):
            path = str(item.get("path") or "").strip()
            line = item.get("line") or item.get("lineStart")
            end = item.get("endLine") or item.get("end_line") or line
        elif isinstance(item, list) and len(item) >= 2:
            path, line = str(item[0]).strip(), item[1]
            end = item[2] if len(item) > 2 else line
        else:
            continue
        if path not in limits:
            continue
        try:
            start_line = max(1, int(line))
            end_line = max(start_line, int(end))
        except (TypeError, ValueError):
            continue
        limit = limits[path]
        if limit <= 0 or start_line > limit:
            continue
        items.append({"path": path, "line": start_line, "end_line": min(end_line, limit)})
        if len(items) >= max_items:
            break
    return items


def _cards(raw: Any) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()[:80]
        items = [
            str(entry).strip()[:200] for entry in (item.get("items") or []) if str(entry).strip()
        ][:6]
        if not title or not items:
            continue
        dot = str(item.get("dot") or "slate")
        cards.append({"dot": dot if dot in DOTS else "slate", "title": title, "items": items})
        if len(cards) >= 5:
            break
    return cards


def _repository_meta(snapshot: repo_scan.RepoSnapshot) -> dict[str, Any] | None:
    origin = snapshot.origin.strip()
    revision = snapshot.revision.strip()
    if not origin or not revision:
        return None
    meta: dict[str, Any] = {"url": origin, "revision": revision}
    host = (urlparse(origin).hostname or "").lower()
    if origin.startswith("https://") and host in {"github.com", "gitlab.com", "gitee.com"}:
        meta["link_mode"] = "web"
    else:
        # 自建 GitLab、内网 HTTP、SSH 源都按本地证据处理，不生成外链
        meta["link_mode"] = "local-only"
        if "gitlab" in host:
            meta["provider"] = "gitlab"
    return meta


def _fit_text(text: str, limit: int = 28) -> str:
    """按显示宽度截断：中日韩字符占 2 个单位，其余占 1。"""
    units = 0
    out: list[str] = []
    for char in text.strip():
        width = 2 if ord(char) > 0x2E80 else 1
        if units + width > limit:
            out.append("…")
            break
        out.append(char)
        units += width
    return "".join(out)


def _evidence_default() -> bool:
    return get_settings().wiki_repo_evidence


def _meta(spec: PageSpec, snapshot: repo_scan.RepoSnapshot, evidence: bool) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "title": spec.title,
        "output": f"{spec.slug}.html",
        "locale": "zh-CN",
        "quality_profile": "showcase",
    }
    if evidence:
        repository = _repository_meta(snapshot)
        if repository:
            meta["repository"] = repository
    return meta


def _key_files_card(graph: dict[str, Any], existing: list[dict[str, Any]]) -> dict[str, Any] | None:
    """关掉证据校验时，把关键文件收敛成一张卡片，保留可读的来源信息。"""
    if existing:
        return None
    paths: list[str] = []
    pool: list[Any] = []
    for key in ("entry", "modules", "storage", "nodes", "participants"):
        value = graph.get(key)
        if isinstance(value, list):
            pool.extend(value)
    for item in pool:
        if not isinstance(item, dict):
            continue
        for source in item.get("sources") or []:
            if isinstance(source, dict):
                path = str(source.get("path") or "").strip()
            elif isinstance(source, list) and source:
                path = str(source[0]).strip()
            else:
                continue
            if path and path not in paths:
                paths.append(path)
    if not paths:
        return None
    return {"dot": "slate", "title": "关键文件", "items": paths[:6]}


LAYER_SIZE = (200, 64)


LAYER_GAP_X = 150


LAYER_GAP_Y = 34


LAYER_START = (60, 60)


LAYER_MAX = {"entry": 1, "modules": 6, "storage": 3}


LAYER_TYPE = {"entry": "frontend", "modules": "backend", "storage": "database"}


def _layer_nodes(
    raw: Any,
    ids: dict[str, str],
    snapshot: repo_scan.RepoSnapshot,
    evidence: bool,
    default_type: str,
    limit: int,
) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    for index, item in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label:
            continue
        raw_id = _sanitize_id(item.get("id"), f"{default_type}-{index}")
        node_id = raw_id
        suffix = 2
        while node_id in ids:
            node_id = f"{raw_id}-{suffix}"
            suffix += 1
        ids[node_id] = node_id
        node_type = str(item.get("type") or default_type).lower()
        node: dict[str, Any] = {
            "id": node_id,
            "type": node_type if node_type in TYPES else default_type,
            "label": _fit_text(label, 24),
        }
        sublabel = str(item.get("sublabel") or "").strip()
        if sublabel:
            node["sublabel"] = _fit_text(sublabel, 36)
        if evidence:
            sources = _source_list(item.get("sources"), snapshot, max_items=2)
            if sources:
                node["sources"] = sources
        nodes.append(node)
        if len(nodes) >= limit:
            break
    return nodes


def build_architecture(
    spec: PageSpec,
    graph: dict[str, Any],
    snapshot: repo_scan.RepoSnapshot,
    evidence: bool | None = None,
) -> dict[str, Any]:
    """三层架构图：入口 → 模块 → 存储/外部，只画相邻层连线。"""
    evidence = _evidence_default() if evidence is None else evidence
    ids: dict[str, str] = {}
    layers = [
        _layer_nodes(graph.get(key), ids, snapshot, evidence, LAYER_TYPE[key], LAYER_MAX[key])
        for key in ("entry", "modules", "storage")
    ]
    components = [node for layer in layers for node in layer]
    if not components:
        raise ApiError(502, "AI_BAD_OUTPUT", "模型没有给出任何组件")

    width, height = LAYER_SIZE
    rows = max(len(layer) for layer in layers) or 1
    x0, y0 = LAYER_START
    for col, layer in enumerate(layers):
        offset = (rows - len(layer)) * (height + LAYER_GAP_Y) / 2
        for row, node in enumerate(layer):
            node["pos"] = [
                x0 + col * (width + LAYER_GAP_X),
                y0 + offset + row * (height + LAYER_GAP_Y),
            ]
            node["size"] = [width, height]

    layer_of = {node["id"]: col for col, layer in enumerate(layers) for node in layer}
    valid = set(layer_of)
    connections: list[dict[str, Any]] = []
    dropped: list[str] = []
    for item in graph.get("connections") or []:
        if not isinstance(item, dict):
            continue
        source = str(item.get("from") or "")
        target = str(item.get("to") or "")
        label = str(item.get("label") or "").strip()
        if source not in valid or target not in valid or not label:
            continue
        if layer_of[target] != layer_of[source] + 1:
            # 跨层/反向连线不进图，改成卡片说明，避免压节点
            dropped.append(f"{label}（{source} → {target}）")
            continue
        connections.append({"from": source, "to": target, "label": _fit_text(label, 30)})
        if len(connections) >= 40:
            break
    if not connections and len(components) > 1:
        raise ApiError(502, "AI_BAD_OUTPUT", "模型没有给出相邻层之间的连线")

    cards = _cards(graph.get("cards"))
    if dropped:
        cards.append(
            {
                "dot": "amber",
                "title": "未入图的依赖",
                "items": dropped[:6],
            }
        )
    omitted = [
        str(item.get("label") or "").strip()
        for item in (graph.get("modules") or [])
        if isinstance(item, dict) and str(item.get("label") or "").strip()
    ][LAYER_MAX["modules"] :]
    if omitted:
        cards.append({"dot": "slate", "title": "其他业务能力", "items": omitted[:6]})
    if not evidence:
        fallback = _key_files_card(graph, cards)
        if fallback:
            cards.append(fallback)

    view_width = x0 * 2 + 2 * (width + LAYER_GAP_X) + width
    view_height = y0 * 2 + rows * (height + LAYER_GAP_Y)
    meta = _meta(spec, snapshot, evidence)
    meta["viewBox"] = [max(1100, view_width), max(480, view_height)]
    payload: dict[str, Any] = {
        "schema_version": 1,
        "diagram_type": "architecture",
        "meta": meta,
        "components": components,
        "connections": connections,
    }
    if cards:
        payload["cards"] = cards
    return payload


ARCH_COMP_KEYS = {
    "id",
    "type",
    "label",
    "sublabel",
    "tag",
    "icon",
    "brand",
    "sources",
    "row",
    "col",
    "pos",
    "size",
}


ARCH_EDGE_KEYS = {
    "id",
    "from",
    "to",
    "label",
    "variant",
    "fromSide",
    "toSide",
    "route",
    "via",
    "labelAt",
    "labelDx",
    "labelDy",
    "labelSegment",
    "width",
}


WF_NODE_KEYS = {
    "id",
    "lane",
    "col",
    "type",
    "label",
    "sublabel",
    "tag",
    "icon",
    "brand",
    "sources",
    "width",
    "height",
    "yOffset",
}


WF_EDGE_KEYS = {
    "id",
    "from",
    "to",
    "label",
    "variant",
    "role",
    "fromSide",
    "toSide",
    "route",
    "via",
    "labelAt",
    "labelDx",
    "labelDy",
    "labelSegment",
    "channelX",
    "channelY",
    "bias",
    "width",
}


VARIANTS = {"default", "emphasis", "security", "dashed"}


ROLES = {"main", "branch", "async", "return", "error"}


def _num_pair(value: Any) -> list[float] | None:
    if isinstance(value, list) and len(value) == 2:
        try:
            return [float(value[0]), float(value[1])]
        except (TypeError, ValueError):
            return None
    return None


def _pick(value: Any, keys: set[str]) -> dict[str, Any]:
    return {key: val for key, val in (value or {}).items() if key in keys}


def _raw_meta(spec: PageSpec, graph: dict[str, Any]) -> dict[str, Any]:
    source = graph.get("meta") if isinstance(graph.get("meta"), dict) else {}
    meta: dict[str, Any] = {
        "title": str(source.get("title") or spec.title)[:120],
        "output": f"{spec.slug}.html",
        "locale": "zh-CN",
        "quality_profile": "showcase",
    }
    subtitle = str(source.get("subtitle") or "").strip()
    if subtitle:
        meta["subtitle"] = subtitle[:160]
    if source.get("visual_preset") in {"classic", "signal-flow", "blueprint", "editorial"}:
        meta["visual_preset"] = source["visual_preset"]
    if source.get("animation") in {"trace", "none"}:
        meta["animation"] = source["animation"]
    view_box = _num_pair(source.get("viewBox"))
    if view_box and view_box[0] >= 320 and view_box[1] >= 240:
        meta["viewBox"] = view_box
    return meta


def sanitize_architecture(
    spec: PageSpec,
    graph: dict[str, Any],
    snapshot: repo_scan.RepoSnapshot,
) -> dict[str, Any]:
    meta = _raw_meta(spec, graph)
    meta["legend"] = {"mode": "all"}
    components: list[dict[str, Any]] = []
    ids: set[str] = set()
    columns = (40, 300, 560, 820)
    for index, item in enumerate(graph.get("components") or []):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label or len(components) >= 26:
            continue
        raw_id = _sanitize_id(item.get("id"), f"node-{index}")
        node_id = raw_id
        suffix = 2
        while node_id in ids:
            node_id = f"{raw_id}-{suffix}"
            suffix += 1
        ids.add(node_id)
        node = _pick(item, ARCH_COMP_KEYS)
        node["id"] = node_id
        node["label"] = label[:80]
        node_type = str(item.get("type") or "backend").lower()
        node["type"] = node_type if node_type in TYPES else "backend"
        pos = _num_pair(item.get("pos"))
        size = _num_pair(item.get("size"))
        if not pos or not size:
            col = index // 6
            row = index % 6
            pos = [columns[min(col, len(columns) - 1)], 40 + row * 100]
            size = [180, 64]
        node["pos"] = pos
        node["size"] = size
        node.pop("sources", None)
        node.pop("row", None)
        node.pop("col", None)
        components.append(node)
    if not components:
        raise ApiError(502, "AI_BAD_OUTPUT", "模型没有给出任何组件")

    connections: list[dict[str, Any]] = []
    for item in graph.get("connections") or []:
        if not isinstance(item, dict):
            continue
        source = str(item.get("from") or "")
        target = str(item.get("to") or "")
        if source not in ids or target not in ids or source == target:
            continue
        edge = _pick(item, ARCH_EDGE_KEYS)
        if edge.get("variant") not in VARIANTS:
            edge.pop("variant", None)
        edge["from"] = source
        edge["to"] = target
        connections.append(edge)
        if len(connections) >= 40:
            break
    if not connections:
        raise ApiError(502, "AI_BAD_OUTPUT", "模型没有给出任何连线")

    payload: dict[str, Any] = {
        "schema_version": 1,
        "diagram_type": "architecture",
        "meta": meta,
        "components": components,
        "connections": connections,
    }
    boundaries = []
    for item in graph.get("boundaries") or []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        wraps = [str(v) for v in (item.get("wraps") or []) if str(v) in ids]
        kind = item.get("kind") if item.get("kind") in {"region", "security-group"} else "region"
        if label and wraps:
            boundaries.append({"kind": kind, "label": label[:60], "wraps": wraps})
    if boundaries:
        payload["boundaries"] = boundaries[:4]
    cards = _cards(graph.get("cards"))
    if cards:
        payload["cards"] = cards
    return payload


def sanitize_workflow(
    spec: PageSpec,
    graph: dict[str, Any],
    snapshot: repo_scan.RepoSnapshot,
) -> dict[str, Any]:
    meta = _raw_meta(spec, graph)
    lanes: list[dict[str, Any]] = []
    lane_ids: set[str] = set()
    for index, item in enumerate(graph.get("lanes") or []):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label:
            continue
        raw_id = _sanitize_id(item.get("id"), f"lane-{index}")
        lane_id = raw_id
        suffix = 2
        while lane_id in lane_ids:
            lane_id = f"{raw_id}-{suffix}"
            suffix += 1
        lane_ids.add(lane_id)
        lanes.append({"id": lane_id, "label": label[:40]})
        if len(lanes) >= 7:
            break
    if len(lanes) < 2:
        raise ApiError(502, "AI_BAD_OUTPUT", "流程图至少需要两个泳道")

    nodes: list[dict[str, Any]] = []
    ids: dict[str, str] = {}
    occupied: set[tuple[str, int]] = set()
    for index, item in enumerate(graph.get("nodes") or []):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label or len(nodes) >= 24:
            continue
        raw_id = _sanitize_id(item.get("id"), f"step-{index}")
        node_id = raw_id
        suffix = 2
        while node_id in ids:
            node_id = f"{raw_id}-{suffix}"
            suffix += 1
        lane = str(item.get("lane") or "")
        if lane not in lane_ids:
            lane = lanes[0]["id"]
        try:
            col = max(0, min(5, int(item.get("col") or 0)))
        except (TypeError, ValueError):
            col = 0
        while (lane, col) in occupied and col < 5:
            col += 1
        if (lane, col) in occupied:
            continue
        occupied.add((lane, col))
        ids[node_id] = node_id
        node = _pick(item, WF_NODE_KEYS)
        node["id"] = node_id
        node["lane"] = lane
        node["col"] = col
        node["label"] = label[:60]
        node_type = str(item.get("type") or "backend").lower()
        node["type"] = node_type if node_type in TYPES else "backend"
        node.pop("sources", None)
        nodes.append(node)
    if len(nodes) < 3:
        raise ApiError(502, "AI_BAD_OUTPUT", "流程图节点太少")

    edges: list[dict[str, Any]] = []
    for item in graph.get("edges") or []:
        if not isinstance(item, dict):
            continue
        source = str(item.get("from") or "")
        target = str(item.get("to") or "")
        if source not in ids or target not in ids or source == target:
            continue
        edge = _pick(item, WF_EDGE_KEYS)
        edge["from"] = source
        edge["to"] = target
        if edge.get("role") not in ROLES:
            edge["role"] = "main"
        if edge.get("variant") not in VARIANTS:
            edge.pop("variant", None)
        edges.append(edge)
        if len(edges) >= 30:
            break
    if not edges:
        raise ApiError(502, "AI_BAD_OUTPUT", "流程图没有连线")

    phases: list[dict[str, Any]] = []
    for index, item in enumerate(graph.get("phases") or []):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label:
            continue
        try:
            start = max(0, min(5, int(item.get("fromCol") or 0)))
            end = max(start, min(5, int(item.get("toCol") or start)))
        except (TypeError, ValueError):
            continue
        phase: dict[str, Any] = {
            "id": _sanitize_id(item.get("id"), f"phase-{index}"),
            "label": label[:40],
            "fromCol": start,
            "toCol": end,
        }
        if item.get("variant") in VARIANTS:
            phase["variant"] = item["variant"]
        phases.append(phase)
        if len(phases) >= 6:
            break

    main_path = [str(step) for step in (graph.get("mainPath") or []) if str(step) in ids]
    pairs = {(edge["from"], edge["to"]) for edge in edges}
    if len(main_path) < 2 or not all(
        (main_path[i], main_path[i + 1]) in pairs for i in range(len(main_path) - 1)
    ):
        main_path = []

    payload: dict[str, Any] = {
        "schema_version": 2,
        "diagram_type": "workflow",
        "meta": meta,
        "lanes": lanes,
        "nodes": nodes,
        "edges": edges,
    }
    if phases:
        payload["phases"] = phases
    if main_path:
        payload["mainPath"] = main_path
    cards = _cards(graph.get("cards"))
    if cards:
        payload["cards"] = cards
    return payload


def build_workflow(
    spec: PageSpec,
    graph: dict[str, Any],
    snapshot: repo_scan.RepoSnapshot,
    evidence: bool | None = None,
) -> dict[str, Any]:
    """业务流程图：2-4 条泳道，4-6 步，按业务顺序排成列。"""
    evidence = _evidence_default() if evidence is None else evidence
    lanes: list[dict[str, Any]] = []
    lane_ids: set[str] = set()
    for index, item in enumerate(graph.get("lanes") or []):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label:
            continue
        raw_lane = _sanitize_id(item.get("id"), f"lane-{index}")
        lane_id = raw_lane
        suffix = 2
        while lane_id in lane_ids:
            lane_id = f"{raw_lane}-{suffix}"
            suffix += 1
        lane_ids.add(lane_id)
        lanes.append({"id": lane_id, "label": _fit_text(label, 16)})
        if len(lanes) >= 5:
            break
    if len(lanes) < 2:
        raise ApiError(502, "AI_BAD_OUTPUT", "流程图至少需要两个泳道")

    nodes: list[dict[str, Any]] = []
    ids: dict[str, str] = {}
    for index, item in enumerate(graph.get("steps") or []):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label or index >= 6:
            continue
        lane = str(item.get("lane") or "")
        if lane not in lane_ids:
            lane = lanes[min(index, len(lanes) - 1)]["id"]
        raw_id = _sanitize_id(item.get("id"), f"step-{index}")
        step_id = raw_id
        suffix = 2
        while step_id in ids:
            step_id = f"{raw_id}-{suffix}"
            suffix += 1
        ids[step_id] = step_id
        node_type = str(item.get("type") or "backend").lower()
        node: dict[str, Any] = {
            "id": step_id,
            "lane": lane,
            "col": index,
            "type": node_type if node_type in TYPES else "backend",
            "label": _fit_text(label, 20),
        }
        sublabel = str(item.get("sublabel") or "").strip()
        if sublabel:
            node["sublabel"] = _fit_text(sublabel, 32)
        nodes.append(node)
    if len(nodes) < 3:
        raise ApiError(502, "AI_BAD_OUTPUT", "流程图步骤太少")

    edges: list[dict[str, Any]] = []
    for item in graph.get("edges") or []:
        if not isinstance(item, dict):
            continue
        source = str(item.get("from") or "")
        target = str(item.get("to") or "")
        label = str(item.get("label") or "").strip()
        if source not in ids or target not in ids or source == target:
            continue
        edge: dict[str, Any] = {"from": source, "to": target}
        if label:
            edge["label"] = _fit_text(label, 24)
        edge["role"] = "main"
        edges.append(edge)
        if len(edges) >= 12:
            break
    if not edges:
        raise ApiError(502, "AI_BAD_OUTPUT", "流程图没有连线")

    cards = _cards(graph.get("cards"))
    payload: dict[str, Any] = {
        "schema_version": 2,
        "diagram_type": "workflow",
        "meta": _meta(spec, snapshot, evidence),
        "lanes": lanes,
        "nodes": nodes,
        "edges": edges,
    }
    if cards:
        payload["cards"] = cards
    return payload


def _main_path(state_ids: dict[str, str], transitions: list[dict[str, Any]]) -> list[str]:
    """优先用模型给的主干；断了就从起点找最长简单路径。"""
    adjacency: dict[str, list[str]] = {}
    incoming: dict[str, int] = {value: 0 for value in state_ids.values()}
    for item in transitions:
        adjacency.setdefault(item["from"], []).append(item["to"])
        incoming[item["to"]] = incoming.get(item["to"], 0) + 1
    starts = [state_ids[name] for name in state_ids if incoming.get(state_ids[name], 0) == 0]
    best: list[str] = []

    def walk(node: str, path: list[str]) -> None:
        nonlocal best
        if len(path) > len(best):
            best = list(path)
        for nxt in adjacency.get(node, []):
            if nxt not in path:
                walk(nxt, path + [nxt])

    for start in starts or list(state_ids.values())[:1]:
        walk(start, [start])
    return best


def build_lifecycle(
    spec: PageSpec,
    graph: dict[str, Any],
    snapshot: repo_scan.RepoSnapshot,
    evidence: bool | None = None,
) -> dict[str, Any]:
    """对象状态流转：主干从左到右，分支状态挂在下面。"""
    evidence = _evidence_default() if evidence is None else evidence
    allowed = {
        "start",
        "active",
        "waiting",
        "decision",
        "success",
        "failure",
        "neutral",
        "external",
    }
    state_ids: dict[str, str] = {}
    states: list[dict[str, Any]] = []
    for index, item in enumerate(graph.get("states") or []):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("label") or "").strip()
        if not name or name in state_ids:
            continue
        raw_state = _sanitize_id(item.get("id"), f"state-{index}")
        state_id = raw_state
        suffix = 2
        while state_id in state_ids.values():
            state_id = f"{raw_state}-{suffix}"
            suffix += 1
        state_ids[name] = state_id
        state_type = str(item.get("type") or "active").lower()
        node: dict[str, Any] = {
            "id": state_id,
            "type": state_type if state_type in allowed else "active",
            "label": _fit_text(name, 16),
        }
        note = str(item.get("note") or "").strip()
        if note:
            # archify lifecycle v3 不支持 state.note，用 sublabel 承载说明
            node["sublabel"] = _fit_text(note, 24)
        states.append(node)
        if len(states) >= 12:
            break
    if len(states) < 2:
        raise ApiError(502, "AI_BAD_OUTPUT", "状态太少")

    transitions: list[dict[str, Any]] = []
    for item in graph.get("transitions") or []:
        if not isinstance(item, dict):
            continue
        source = state_ids.get(str(item.get("from") or "").strip())
        target = state_ids.get(str(item.get("to") or "").strip())
        if not source or not target or source == target:
            continue
        edge: dict[str, Any] = {"from": source, "to": target}
        label = str(item.get("label") or "").strip()
        if label:
            edge["label"] = _fit_text(label, 44)
        transitions.append(edge)
        if len(transitions) >= 30:
            break

    main_path: list[str] = []
    raw_path = [state_ids.get(str(name).strip()) for name in (graph.get("mainPath") or [])]
    raw_path = [item for item in raw_path if item]
    if len(raw_path) >= 2:
        pairs = {(item["from"], item["to"]) for item in transitions}
        if all((raw_path[i], raw_path[i + 1]) in pairs for i in range(len(raw_path) - 1)):
            main_path = raw_path
    if not main_path:
        main_path = _main_path(state_ids, transitions)
    if len(main_path) < 2:
        main_path = [states[0]["id"], states[1]["id"]]
        transitions.append({"from": main_path[0], "to": main_path[1]})

    cards = _cards(graph.get("cards"))
    payload: dict[str, Any] = {
        "schema_version": 3,
        "diagram_type": "lifecycle",
        "meta": _meta(spec, snapshot, evidence),
        "mainPath": main_path,
        "states": states,
        "transitions": transitions,
    }
    if cards:
        payload["cards"] = cards
    return payload


def build_sequence(
    spec: PageSpec,
    graph: dict[str, Any],
    snapshot: repo_scan.RepoSnapshot,
    evidence: bool | None = None,
) -> dict[str, Any]:
    evidence = _evidence_default() if evidence is None else evidence
    participants: list[dict[str, Any]] = []
    ids: set[str] = set()
    for index, item in enumerate(graph.get("participants") or []):
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        if not label:
            continue
        raw_id = _sanitize_id(item.get("id"), f"party-{index}")
        party_id = raw_id
        suffix = 2
        while party_id in ids:
            party_id = f"{raw_id}-{suffix}"
            suffix += 1
        ids.add(party_id)
        node_type = str(item.get("type") or "backend").strip().lower()
        node: dict[str, Any] = {
            "id": party_id,
            "type": node_type if node_type in TYPES else "backend",
            "label": _fit_text(label, 20),
        }
        sublabel = str(item.get("sublabel") or "").strip()
        if sublabel:
            node["sublabel"] = _fit_text(sublabel, 20)
        if evidence:
            sources = _source_list(item.get("sources"), snapshot, max_items=2)
            if sources:
                node["sources"] = sources
        participants.append(node)
        if len(participants) >= 10:
            break
    if len(participants) < 2:
        raise ApiError(502, "AI_BAD_OUTPUT", "时序图参与者少于 2 个")

    start_y = 180
    y = start_y
    messages: list[dict[str, Any]] = []
    for index, item in enumerate(graph.get("messages") or []):
        if not isinstance(item, dict):
            continue
        source = str(item.get("from") or "")
        target = str(item.get("to") or "")
        label = str(item.get("label") or "").strip()
        if source not in ids or target not in ids or source == target or not label:
            continue
        variant = str(item.get("variant") or "default")
        node: dict[str, Any] = {
            "id": f"message-{index + 1}",
            "from": source,
            "to": target,
            "y": y,
            "label": _fit_text(label, 56),
        }
        note = str(item.get("note") or "").strip()
        note_lines = 0
        if note:
            node["note"] = _fit_text(note, 44)
            units = sum(2 if ord(ch) > 0x2E80 else 1 for ch in node["note"])
            note_lines = max(1, -(-units // 22))
        if variant in ("default", "emphasis", "security", "dashed", "return"):
            node["variant"] = variant
        messages.append(node)
        # 有 note 的消息多留出行高，避免 note 压到下一条消息
        y += 64 + max(0, note_lines - 1) * 20
        if len(messages) >= MAX_MESSAGES:
            break
    if not messages:
        raise ApiError(502, "AI_BAD_OUTPUT", "模型没有给出任何时序消息")

    segments: list[dict[str, Any]] = []
    for item in graph.get("segments") or []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()
        try:
            first = int(item.get("fromMessage") or 0)
            last = int(item.get("toMessage") or 0)
        except (TypeError, ValueError):
            continue
        if not label or first < 1 or last < first or first > len(messages):
            continue
        top = messages[min(first, len(messages)) - 1]["y"] - 30
        bottom = messages[min(last, len(messages)) - 1]["y"] + 30
        segments.append({"from": max(150, top), "to": bottom, "label": _fit_text(label, 24)})
        if len(segments) >= 5:
            break

    # 激活条：谁在某条消息上出现，就把那一段画出来；重叠区间合并
    spans: dict[str, list[list[int]]] = {}
    for message in messages:
        for party in {message["from"], message["to"]}:
            spans.setdefault(party, []).append([message["y"] - 20, message["y"] + 20])
    activations: list[dict[str, Any]] = []
    for party, ranges in spans.items():
        merged: list[list[int]] = []
        for start, end in sorted(ranges):
            if merged and start <= merged[-1][1] + 10:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        for start, end in merged:
            activations.append({"participant": party, "from": start, "to": end})

    meta = _meta(spec, snapshot, evidence)
    summary = str(graph.get("summary") or "").strip()
    if summary:
        meta["subtitle"] = summary[:120]
    payload: dict[str, Any] = {
        "schema_version": 1,
        "diagram_type": "sequence",
        "meta": meta,
        "participants": participants,
        "messages": messages,
    }
    if segments:
        payload["segments"] = segments
    if activations:
        payload["activations"] = activations
    cards = _cards(graph.get("cards"))
    omitted = [
        str(item.get("label") or "").strip()
        for item in (graph.get("modules") or [])
        if isinstance(item, dict) and str(item.get("label") or "").strip()
    ][LAYER_MAX["modules"] :]
    if omitted:
        cards.append({"dot": "slate", "title": "其他业务能力", "items": omitted[:6]})
    if not evidence:
        fallback = _key_files_card(graph, cards)
        if fallback:
            cards.append(fallback)
    if cards:
        payload["cards"] = cards
    return payload
