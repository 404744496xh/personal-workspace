"""API 调试页 AI 助手：对话式生成/修改请求，解释响应和排查失败。

上下文里带方法、URL、请求体、表单字段、参数和脱敏后的请求头/响应头，不包含认证密钥字段；
同时按项目补齐 Swagger / OpenAPI 导入的接口文档、项目环境列表，避免模型凭空猜字段。
模型输出要求为 JSON（reply + 可选 suggestion），解析失败时退回纯文本回复。
"""

import json
import re
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError
from app.modules.apis.models import ApiRequest
from app.modules.apis.schemas import (
    METHODS,
    ApiAiChatRequest,
    ApiAiChatResponse,
    ApiAiRequestContext,
    ApiAiSuggestion,
    ApiFormField,
    KeyValueItem,
)
from app.modules.projects.models import Project
from app.modules.settings import service as settings_service

BODY_TYPES = ("json", "text", "none")
CONTEXT_CLIP = 12_000
MAX_MESSAGES = 20
MAX_HISTORY_CHARS = 8_000
MAX_MATCHED_APIS = 3
MAX_ENDPOINT_INDEX = 40
MAX_API_ROWS = 500
MAX_DOC_TEXT_CHARS = 1_200
MAX_WORKSPACE_CHARS = 12_000
MAX_ENV_URL_CHARS = 500
SENSITIVE_KEY = re.compile(
    r"(authorization|cookie|token|secret|api[-_]?key|password|session)", re.IGNORECASE
)
SUGGESTION_KEYS = (
    "method", "url", "params", "headers", "bodyType", "body_type", "body",
)

SYSTEM_PROMPT = """你是个人工作台 API 调试页的 AI 助手。用户会提供当前请求和最近一次响应，并可能用多轮对话让你：
1. 根据接口用途写或修改请求体，或直接给出当前请求体的优化版本；
2. 补全或修改查询参数、请求头、请求方法、URL；
3. 根据自然语言或接口文档生成完整请求配置；
4. 解释响应状态码、字段含义和业务问题；
5. 根据报错排查请求失败原因并给出修改建议；
6. 根据响应 JSON 生成 TypeScript 类型等辅助内容。

规则：
- 使用中文，回复简洁、直接、可操作。
- 不要编造不存在的接口地址或字段；信息不足时在 reply 里明确说明还需要什么。
- 仅输出一个 JSON 对象，不要 Markdown 代码围栏或额外说明，格式：
{
  "reply": "给用户的回复，可包含简短要点",
  "suggestion": {
    "method": "可选，GET/POST/PUT/PATCH/DELETE/HEAD/OPTIONS",
    "url": "可选，请求 URL",
    "params": [{"key": "参数名", "value": "参数值", "enabled": true}],
    "headers": [{"key": "请求头名", "value": "请求头值", "enabled": true}],
    "bodyType": "可选，json / text / none",
    "body": "可选，完整请求体字符串；bodyType 为 json 时必须是合法 JSON 文本"
  }
}
- 只有需要修改请求时才给 suggestion，且只包含要修改的字段；不要输出未修改的字段。
- suggestion 里的 params / headers 必须是完整列表，不要只给新增项；不要写 Authorization、Cookie、API Key 等敏感认证信息。
- 如果只是在解释响应、回答概念、生成类型或正常聊天，不需要修改请求，可以省略 suggestion 或设为 null。
- 如果用户粘贴了接口文档或自然语言需求要新建请求，可在 suggestion 里给出 method、url、params、headers、bodyType、body 中需要的字段。
- 如果系统提示里带了「工作台补充数据」（当前项目接口文档、环境信息等），写请求体/参数或解释响应时优先依据其中的真实字段、枚举和示例；文档没覆盖的字段明确说明还缺什么，不要编造。接口清单只用于确认路径与方法，不要引用清单里不存在的接口。
- bodyType 为 form-data 时，当前表单字段在 formFields 中；suggestion 不支持修改 formFields，如需调整请在 reply 里给出字段建议由用户手动修改。
- 上下文中请求体/响应体里的敏感字段值已用 "***" 代替；生成的新 body 如果保留这些字段，请把对应值保持为 "***"，后端会自动还原原值。
"""


def _clip(value: str, limit: int = CONTEXT_CLIP) -> str:
    text = value or ""
    if len(text) <= limit:
        return text
    return text[:limit] + "\n…（内容过长，已截断）"


def _mask_items(items: list[KeyValueItem], limit: int = 50) -> list[dict]:
    result: list[dict] = []
    for item in items[:limit]:
        row: dict = {
            "key": item.key,
            "value": "***" if SENSITIVE_KEY.search(item.key or "") else item.value,
            "enabled": bool(item.enabled),
        }
        if item.description:
            row["description"] = item.description
        result.append(row)
    return result


def _mask_json_value(value):
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if SENSITIVE_KEY.search(str(key)) and isinstance(item, str) and item:
                result[key] = "***"
            else:
                result[key] = _mask_json_value(item)
        return result
    if isinstance(value, list):
        return [_mask_json_value(item) for item in value]
    return value


def _mask_body(body: str) -> str:
    """JSON 请求/响应体里的密码、token 等敏感字段发给模型前先替换成 ***。"""
    raw = body or ""
    try:
        parsed = json.loads(raw)
    except ValueError:
        return raw
    masked = _mask_json_value(parsed)
    if masked == parsed:
        return raw
    return json.dumps(masked, ensure_ascii=False, indent=2)


def _restore_sensitive_body(new_body: str, original_body: str) -> str:
    """模型保留的 *** 占位符用原请求体里的真实值还原，避免应用建议时把凭据覆盖掉。"""
    try:
        new_value = json.loads(new_body or "")
        original = json.loads(original_body or "")
    except ValueError:
        return new_body

    def restore(current, original_value) -> bool:
        changed = False
        if isinstance(current, dict) and isinstance(original_value, dict):
            for key, item in list(current.items()):
                if key not in original_value:
                    continue
                old = original_value[key]
                if (
                    SENSITIVE_KEY.search(str(key))
                    and item == "***"
                    and isinstance(old, str)
                    and old
                ):
                    current[key] = old
                    changed = True
                elif isinstance(item, (dict, list)) and isinstance(old, (dict, list)):
                    if restore(item, old):
                        changed = True
        elif isinstance(current, list) and isinstance(original_value, list):
            for index, item in enumerate(current):
                if index >= len(original_value):
                    continue
                if isinstance(item, (dict, list)) and isinstance(
                    original_value[index], (dict, list)
                ):
                    if restore(item, original_value[index]):
                        changed = True
        return changed

    if not restore(new_value, original):
        return new_body
    return json.dumps(new_value, ensure_ascii=False, indent=2)


def _mask_form_fields(items: list[ApiFormField], limit: int = 50) -> list[dict]:
    result: list[dict] = []
    for item in items[:limit]:
        row: dict = {
            "key": item.key,
            "value": "***" if SENSITIVE_KEY.search(item.key or "") else item.value,
            "enabled": bool(item.enabled),
            "kind": item.kind,
        }
        if item.description:
            row["description"] = item.description
        result.append(row)
    return result


def context_payload(context: ApiAiRequestContext) -> dict:
    response = None
    if context.response is not None:
        response = {
            "statusCode": context.response.status_code,
            "statusText": context.response.status_text,
            "durationMs": context.response.duration_ms,
            "error": _clip(context.response.error, 2000),
            "headers": _mask_items(context.response.headers, 30),
            "body": _clip(_mask_body(context.response.body)),
        }
    return {
        "title": context.title,
        "project": context.project,
        "projectName": context.project_name,
        "requestName": context.request_name,
        "environment": context.environment,
        "authType": context.auth_type,
        "method": context.method,
        "url": context.url,
        "bodyType": context.body_type,
        "body": _clip(_mask_body(context.body)),
        "formFields": _mask_form_fields(context.form_fields),
        "params": _mask_items(context.params),
        "headers": _mask_items(context.headers),
        "response": response,
    }


def _query_tokens(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens = [word for word in re.findall(r"[a-z0-9][a-z0-9_./-]{1,}", lowered)]
    for run in re.findall(r"[\u4e00-\u9fff]{2,}", lowered):
        tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    seen: list[str] = []
    for token in tokens:
        if token and token not in seen:
            seen.append(token)
    return seen[:30]


def _path_of(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    # 前端 URL 可能是 {{baseUrl}}/api/users 这样的模板
    raw = re.sub(r"^\{\{[^{}]+\}\}", "", raw)
    if "://" in raw or raw.startswith("//"):
        raw = urlsplit(raw).path or ""
    else:
        raw = raw.split("?", 1)[0].split("#", 1)[0]
    path = raw.strip()
    if not path:
        return ""
    if not path.startswith("/"):
        path = "/" + path
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    return path


def _segment_match(left: str, right: str) -> bool:
    left_parts = [part for part in left.split("/") if part]
    right_parts = [part for part in right.split("/") if part]
    if len(left_parts) != len(right_parts):
        return False
    for a, b in zip(left_parts, right_parts, strict=False):
        if a == b:
            continue
        if a.startswith("{") and a.endswith("}"):
            continue
        if b.startswith("{") and b.endswith("}"):
            continue
        if a.startswith(":") or b.startswith(":"):
            continue
        return False
    return True


def _api_score(row: ApiRequest, context: ApiAiRequestContext, tokens: list[str]) -> int:
    score = 0
    method = (context.method or "").strip().upper()
    row_method = (row.method or "").strip().upper()
    if method and row_method == method:
        score += 10
    current_path = _path_of(context.url)
    row_path = _path_of(row.url or "")
    if current_path and row_path:
        if current_path == row_path:
            score += 100
        elif _segment_match(current_path, row_path):
            score += 80
    haystack = " ".join(
        [row.title or "", row.url or "", row.group_name or "", row.method or ""]
    ).lower()
    score += sum(12 for token in tokens if token in haystack)
    return score


def _trim_docs(value, depth: int = 0):
    if isinstance(value, str):
        return value[:MAX_DOC_TEXT_CHARS]
    if isinstance(value, list):
        return [_trim_docs(item, depth + 1) for item in value[:60]]
    if isinstance(value, dict):
        if depth > 6:
            return "…"
        return {
            str(key): _trim_docs(item, depth + 1)
            for key, item in value.items()
            if str(key).lower() not in ("token", "password", "secret", "api_key", "apikey")
        }
    return value


def _api_context_entry(row: ApiRequest) -> dict:
    entry = {
        "title": row.title,
        "method": row.method,
        "url": row.url or "",
    }
    if row.group_name:
        entry["group"] = row.group_name
    if row.docs:
        entry["docs"] = _trim_docs(row.docs)
    return entry


def _environment_context(project: Project) -> list[dict]:
    result: list[dict] = []
    for item in project.environments or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        url = str(item.get("url") or "").strip()
        if not name and not url:
            continue
        auth = item.get("auth") if isinstance(item.get("auth"), dict) else {}
        entry: dict = {
            "name": name,
            "url": url[:MAX_ENV_URL_CHARS],
            "authType": str(auth.get("type") or "none"),
        }
        auto = auth.get("autoLogin")
        if isinstance(auto, dict) and auto.get("enabled"):
            entry["autoLogin"] = True
        result.append(entry)
        if len(result) >= 10:
            break
    return result


async def _resolve_project(
    session: AsyncSession, owner: str, context: ApiAiRequestContext
) -> Project | None:
    name = (context.project_name or "").strip()
    if name:
        row = await session.scalar(
            select(Project).where(Project.owner == owner, Project.name == name)
        )
        if row is not None:
            return row
    title = (context.project or "").strip()
    if title:
        return await session.scalar(
            select(Project)
            .where(Project.owner == owner, Project.title == title)
            .order_by(Project.created_at.asc())
            .limit(1)
        )
    return None


async def _workspace_context(
    session: AsyncSession,
    owner: str,
    context: ApiAiRequestContext,
    conversation: list[dict[str, str]],
) -> dict:
    """按当前项目补齐接口文档、环境与 formFields，控制总量避免 token 膨胀。"""
    project = await _resolve_project(session, owner, context)
    request_row = None
    if (context.request_name or "").strip():
        request_row = await session.scalar(
            select(ApiRequest).where(
                ApiRequest.owner == owner, ApiRequest.name == context.request_name.strip()
            )
        )
    if project is None and request_row is not None and request_row.project:
        project = await session.scalar(
            select(Project).where(
                Project.owner == owner, Project.name == request_row.project
            )
        )

    payload: dict = {}
    if project is not None:
        payload["project"] = {"name": project.name, "title": project.title}
        environments = _environment_context(project)
        if environments:
            payload["environments"] = environments

    project_name = project.name if project is not None else (request_row.project if request_row else None)
    rows: list[ApiRequest] = []
    if project_name:
        rows = list(
            await session.scalars(
                select(ApiRequest)
                .where(ApiRequest.owner == owner, ApiRequest.project == project_name)
                .order_by(ApiRequest.updated_at.desc())
                .limit(MAX_API_ROWS)
            )
        )
    elif request_row is not None:
        rows = [request_row]

    matched: list[ApiRequest] = []
    if request_row is not None and request_row.docs:
        matched.append(request_row)
    query_text = " ".join(
        [
            context.title or "",
            context.url or "",
            *[
                item["content"][:500]
                for item in conversation[-2:]
                if item.get("role") == "user"
            ],
        ]
    )
    tokens = _query_tokens(query_text)
    if rows:
        others = [row for row in rows if request_row is None or row.name != request_row.name]
        scored = [
            (_api_score(row, context, tokens), row)
            for row in others
            if row.docs
        ]
        scored = [(score, row) for score, row in scored if score >= 30]
        scored.sort(key=lambda item: item[0], reverse=True)
        for _, row in scored[: max(0, MAX_MATCHED_APIS - len(matched))]:
            if all(existing.name != row.name for existing in matched):
                matched.append(row)
    if matched:
        payload["apis"] = [_api_context_entry(row) for row in matched]
        payload["apisNote"] = (
            "以上为当前请求或同项目匹配到的接口文档；字段以文档为准。"
            if any(row.docs for row in matched)
            else "匹配到的接口暂无详细文档。"
        )
    elif rows:
        keyword_rows = [
            row
            for row in rows
            if any(
                token
                in " ".join([row.title or "", row.url or "", row.group_name or ""]).lower()
                for token in tokens
            )
        ]
        index_rows = keyword_rows if keyword_rows else rows
        payload["endpointIndex"] = [
            f"{row.method} {row.url}" + (f" — {row.title}" if row.title else "")
            for row in index_rows[:MAX_ENDPOINT_INDEX]
        ]
        if len(index_rows) > MAX_ENDPOINT_INDEX:
            payload["endpointIndexTotal"] = len(index_rows)
        payload["endpointIndexNote"] = "同项目已导入的接口清单（节选），用于确认路径与方法。"
    if not payload:
        return {}
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if len(text) > MAX_WORKSPACE_CHARS:
        payload = {"truncated": True, "preview": text[:MAX_WORKSPACE_CHARS]}
    return payload


def build_system_prompt(
    context: ApiAiRequestContext, workspace: dict | None = None
) -> str:
    payload = json.dumps(context_payload(context), ensure_ascii=False, indent=2)
    prompt = f"{SYSTEM_PROMPT}\n当前请求与最近响应（已脱敏）：\n{payload}"
    if workspace:
        extra = json.dumps(workspace, ensure_ascii=False, indent=2)
        prompt += (
            "\n\n工作台补充数据（来自当前项目的接口文档、环境与接口清单，已脱敏；"
            "生成请求或解释响应时优先依据其中真实字段与示例，未覆盖的不要编造）：\n"
            + _clip(extra, MAX_WORKSPACE_CHARS)
        )
    return prompt


def _strip_fence(text: str) -> str:
    value = text.strip()
    if not value.startswith("```"):
        return value
    lines = value.splitlines()
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _extract_json(raw: str) -> dict | None:
    text = _strip_fence(raw)
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except (ValueError, TypeError):
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
        return data if isinstance(data, dict) else None
    except (ValueError, TypeError):
        return None


def _first_key(raw: dict, *keys: str):
    for key in keys:
        if key in raw:
            return raw[key]
    return None


def _parse_items(raw) -> list[KeyValueItem] | None:
    if not isinstance(raw, list):
        return None
    items: list[KeyValueItem] = []
    for entry in raw[:50]:
        if isinstance(entry, dict):
            key = entry.get("key", entry.get("name", ""))
            value = entry.get("value", "")
            enabled = entry.get("enabled", True)
        elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
            key, value = entry[0], entry[1]
            enabled = True
        else:
            continue
        key_text = "" if key is None else str(key).strip()[:256]
        value_text = "" if value is None else str(value)[:8000]
        if not key_text and not value_text:
            continue
        items.append(
            KeyValueItem(
                key=key_text,
                value=value_text,
                enabled=enabled if isinstance(enabled, bool) else True,
            )
        )
    return items


def _parse_suggestion(raw) -> ApiAiSuggestion | None:
    if not isinstance(raw, dict):
        return None
    updates: dict = {}
    method = raw.get("method")
    if isinstance(method, str):
        normalized = method.strip().upper()
        if normalized in METHODS:
            updates["method"] = normalized
    url = raw.get("url")
    if isinstance(url, str) and url.strip():
        updates["url"] = url.strip()[:4096]
    body_type = _first_key(raw, "bodyType", "body_type")
    if isinstance(body_type, str):
        normalized = body_type.strip().lower()
        if normalized in BODY_TYPES:
            updates["body_type"] = normalized
    body = raw.get("body")
    if isinstance(body, (dict, list)):
        updates["body"] = json.dumps(body, ensure_ascii=False, indent=2)
        updates.setdefault("body_type", "json")
    elif isinstance(body, str) and body.strip():
        cleaned = _strip_fence(body) if body.strip().startswith("```") else body
        updates["body"] = cleaned[:200_000]
    params = _parse_items(_first_key(raw, "params", "query", "queryParams"))
    if params is not None:
        updates["params"] = params
    headers = _parse_items(raw.get("headers"))
    if headers is not None:
        updates["headers"] = headers
    if not updates:
        return None
    return ApiAiSuggestion(**updates)


def parse_output(raw: str) -> ApiAiChatResponse:
    text = (raw or "").strip()
    data = _extract_json(text)
    if data is None:
        return ApiAiChatResponse(reply=(text[:8000] or "AI 未返回内容，请重试"))
    reply = data.get("reply")
    suggestion_raw = data.get("suggestion")
    if suggestion_raw is None and any(key in data for key in SUGGESTION_KEYS):
        suggestion_raw = data
    suggestion = _parse_suggestion(suggestion_raw)
    reply_text = reply.strip() if isinstance(reply, str) else ""
    if not reply_text:
        reply_text = "已根据当前请求生成修改建议。" if suggestion else (text[:8000] or "AI 未返回内容")
    return ApiAiChatResponse(reply=reply_text[:8000], suggestion=suggestion)


def _conversation(payload: ApiAiChatRequest) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for item in payload.messages[-MAX_MESSAGES:]:
        content = item.content.strip()
        if not content:
            continue
        messages.append({"role": item.role, "content": _clip(content, MAX_HISTORY_CHARS)})
    if not messages or messages[-1]["role"] != "user":
        raise ApiError.bad_request("请先输入要问 AI 的内容")
    return messages


async def chat(
    session: AsyncSession,
    owner: str,
    payload: ApiAiChatRequest,
) -> ApiAiChatResponse:
    conversation = _conversation(payload)
    settings = await settings_service.get_settings(session, owner)
    client = settings_service.ai_client_for(settings, "api_chat", get_settings())
    workspace = await _workspace_context(session, owner, payload.context, conversation)
    messages = [
        {"role": "system", "content": build_system_prompt(payload.context, workspace)}
    ]
    messages.extend(conversation)
    raw = await client.chat(messages)
    answer = parse_output(raw)
    if answer.suggestion is not None and answer.suggestion.body:
        answer.suggestion.body = _restore_sensitive_body(
            answer.suggestion.body, payload.context.body
        )
    return answer
