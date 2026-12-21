"""后台管理接口：用户、调用日志、在线调接口。

只允许 admin 角色访问；权限判断复用 current_identity。
"""

import base64
import binascii
import csv
import io
import json
import mimetypes
import re
import time
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit, server_settings
from app.core.db import get_session, isoformat, utcnow
from app.core.deps import Identity, current_identity
from app.core.errors import ApiError
from app.core.schemas import ApiModel
from app.modules.admin import audit as admin_audit
from app.modules.admin import system_status
from app.modules.auth import service as auth
from app.modules.auth.models import ApiToken, User, UserSession

router = APIRouter(prefix="/admin/api", tags=["admin"])

API_PREFIX = "/api/v1"
PAGE_PREFIX = "/workspace/api"
ALLOWED_CALL_PREFIXES = (
    f"{API_PREFIX}/",
    f"{PAGE_PREFIX}/",
)
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}
MAX_CALL_UPLOAD_BYTES = 32 * 1024 * 1024

CATEGORY_ORDER = (
    "auth",
    "projects",
    "todos",
    "notes",
    "diagrams",
    "wiki",
    "commands",
    "skills",
    "search",
    "changes",
    "backup",
    "attachments",
    "legacy",
    "images",
    "workspace-page",
)
CATEGORY_LABELS = {
    "auth": "认证",
    "projects": "项目",
    "todos": "待办",
    "notes": "笔记",
    "diagrams": "图表",
    "wiki": "项目 Wiki",
    "commands": "快捷命令",
    "skills": "技能",
    "search": "搜索",
    "changes": "变更同步",
    "backup": "备份",
    "attachments": "附件",
    "legacy": "旧版报告",
    "images": "图片",
    "workspace-page": "工作台设置与报告",
    "other": "其他",
}
# 接口列表里的中文名称；新增路由时在这里补一条，避免显示英文函数名
ENDPOINT_LABELS = {
    "POST /auth/register": "注册账号",
    "POST /auth/login": "登录",
    "POST /auth/logout": "退出登录",
    "GET /auth/me": "当前用户",
    "PATCH /auth/profile": "修改显示名称",
    "POST /auth/password": "修改密码",
    "GET /auth/tokens": "令牌列表",
    "POST /auth/tokens": "创建令牌",
    "DELETE /auth/tokens/{token_id}": "吊销令牌",
    "GET /projects": "项目列表",
    "POST /projects": "创建项目",
    "PUT /projects/{name}": "更新项目",
    "DELETE /projects/{name}": "删除项目",
    "PUT /projects/{name}/modules/rename": "重命名模块",
    "GET /projects/{name}/agents": "读取 AGENTS.md",
    "PUT /projects/{name}/agents": "保存 AGENTS.md",
    "GET /projects/{name}/git": "读取 Git 历史",
    "PUT /projects/{name}/git": "保存 Git 历史",
    "DELETE /projects/{name}/git": "清空 Git 历史",
    "GET /projects/{name}/git/{hash}": "查看单条提交",
    "POST /projects/{name}/local-sync": "同步本地文件夹",
    "POST /projects/{name}/git/sync": "同步 Git 历史",
    "GET /todos": "待办列表",
    "POST /todos": "创建待办",
    "GET /todos/{name}": "待办详情",
    "PUT /todos/{name}": "更新待办",
    "DELETE /todos/{name}": "删除待办",
    "GET /notes": "笔记列表",
    "POST /notes": "创建笔记",
    "POST /notes/ai-edit": "AI 编辑笔记",
    "GET /notes/{name}": "笔记详情",
    "PUT /notes/{name}": "更新笔记",
    "DELETE /notes/{name}": "删除笔记",
    "GET /diagrams": "图表列表",
    "POST /diagrams": "创建图表",
    "GET /diagrams/{name}": "图表详情",
    "PUT /diagrams/{name}": "更新图表",
    "DELETE /diagrams/{name}": "删除图表",
    "POST /projects/{project}/wiki/generate": "生成项目 Wiki",
    "GET /projects/{project}/wiki/jobs/latest": "最近生成任务",
    "GET /projects/{project}/wiki/jobs/{job_id}": "生成任务状态",
    "GET /projects/{project}/wiki": "架构页列表",
    "GET /projects/{project}/wiki/{slug}": "架构页详情",
    "PUT /projects/{project}/wiki/{slug}": "保存架构页",
    "DELETE /projects/{project}/wiki/{slug}": "删除架构页",
    "GET /projects/{project}/wiki/{slug}/raw": "读取架构页 HTML",
    "GET /commands": "快捷命令列表",
    "POST /commands": "创建快捷命令",
    "GET /commands/{name}": "快捷命令详情",
    "PUT /commands/{name}": "更新快捷命令",
    "DELETE /commands/{name}": "删除快捷命令",
    "GET /skills": "技能列表",
    "POST /skills": "导入技能压缩包",
    "GET /skills/{name}": "技能详情",
    "PUT /skills/{name}": "更新技能",
    "DELETE /skills/{name}": "删除技能",
    "PUT /skills/{name}/projects": "绑定技能项目",
    "GET /skills/{name}/download": "下载技能压缩包",
    "GET /skills/{name}/file": "读取技能文件",
    "GET /search": "全局搜索",
    "GET /changes": "增量变更",
    "GET /backup": "导出备份",
    "POST /backup": "导入备份",
    "GET /backup/snapshots": "备份快照列表",
    "POST /backup/snapshots": "创建备份快照",
    "GET /backup/snapshots/{name}/download": "下载备份快照",
    "POST /backup/snapshots/{name}/restore": "恢复备份快照",
    "DELETE /backup/snapshots/{name}": "删除备份快照",
    "POST /report": "生成报告（旧版）",
    "POST /images": "上传图片（旧入口）",
    "POST /attachments": "上传附件",
    "GET /attachments": "附件列表",
    "GET /attachments/{attachment_id}/text": "读取附件文本",
    "GET /workspace/api/settings": "读取设置",
    "PUT /workspace/api/settings": "保存设置",
    "GET /workspace/api/report-defaults": "读取报告默认要求",
    "POST /workspace/api/ai-test": "测试 AI 接口",
    "GET /workspace/api/note-templates": "读取笔记模板",
    "PUT /workspace/api/note-templates": "保存笔记模板",
    "POST /workspace/api/note-summary": "生成笔记摘要",
    "POST /workspace/api/ai-import": "AI 拆解导入",
    "POST /workspace/api/report": "生成报告",
}


class UserRow(ApiModel):
    id: str = Field(description="用户 id")
    username: str = Field(description="用户名")
    display_name: str = Field(description="显示名称")
    role: str = Field(description="角色：admin / member")
    disabled: bool = Field(description="是否已停用")
    created_at: str = Field(description="创建时间（ISO 8601）")
    last_login_at: str | None = Field(default=None, description="最近登录时间（ISO 8601）")
    last_active_at: str | None = Field(default=None, description="最近活跃时间（取请求日志与登录时间较新者）")
    api_token_count: int = Field(default=0, description="未吊销的 API 令牌数量")
    session_count: int = Field(default=0, description="当前有效的登录会话数量")


class CreateUserRequest(ApiModel):
    username: str = Field(min_length=3, max_length=32, description="用户名：3–32 位小写字母 / 数字 / 下划线 / 连字符")
    password: str = Field(description="密码：10–128 位，需同时包含字母和数字")
    display_name: str | None = Field(default=None, max_length=64, description="显示名称，最长 64")
    role: str | None = Field(default=None, description="角色：admin / member；其他值按 member 处理")


class UpdateUserRequest(ApiModel):
    display_name: str | None = Field(default=None, max_length=64, description="显示名称；不传保持不变")
    role: str | None = Field(default=None, description="角色：admin / member")
    disabled: bool | None = Field(default=None, description="是否停用；停用会同时注销该用户全部会话")


class ResetPasswordRequest(ApiModel):
    password: str = Field(description="新密码：10–128 位，需同时包含字母和数字")


class RevokeTokensResult(ApiModel):
    revoked: int = Field(description="本次吊销的 API 令牌数量")


class CallFile(ApiModel):
    field: str = Field(default="file", description="multipart 文件字段名")
    filename: str = Field(default="upload.bin", description="上传文件名")
    content_base64: str = Field(description="文件内容 base64 编码，解码后单文件不超过 32MB")


class CallRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "method": "GET",
                "path": "/api/v1/todos",
                "body": None,
                "files": [],
            }
        }
    )

    method: str = Field(default="GET", description="HTTP 方法：GET / POST / PUT / PATCH / DELETE")
    path: str = Field(description="接口路径，必须以 / 开头且属于 /api/v1/ 或 /workspace/api/")
    body: str | None = Field(default=None, description="请求体文本（JSON 字符串或纯文本）")
    files: list[CallFile] = Field(default_factory=list, description="multipart 上传文件列表")


class CallResult(ApiModel):
    status: int = Field(description="被调接口返回的 HTTP 状态码")
    duration_ms: int = Field(description="调用耗时（毫秒）")
    content_type: str = Field(description="响应 Content-Type")
    body: str = Field(description="响应体文本（二进制响应为 base64 或描述）")
    headers: dict[str, str] = Field(default_factory=dict, description="响应头字典")


class EndpointQueryParam(ApiModel):
    name: str = Field(description="查询参数名")
    required: bool = Field(default=False, description="是否必填")
    default: str | None = Field(default=None, description="默认值")
    description: str | None = Field(default=None, description="参数说明")


class EndpointItem(ApiModel):
    method: str = Field(description="HTTP 方法")
    path: str = Field(description="接口路径")
    label: str = Field(description="接口中文名称")
    path_params: list[str] = Field(default_factory=list, description="路径参数名列表")
    body_kind: str = Field(default="none", description="请求体类型：none / json / form / multipart")
    body_template: str | None = Field(default=None, description="请求体 JSON 骨架")
    query_params: list[EndpointQueryParam] = Field(default_factory=list, description="查询参数列表")
    file_fields: list[str] = Field(default_factory=list, description="multipart 文件字段名列表")
    suggested_query: str = Field(default="", description="建议附带的查询字符串（如 confirm=true）")


class EndpointGroup(ApiModel):
    key: str = Field(description="分类键（按业务域）")
    label: str = Field(description="分类中文名称")
    items: list[EndpointItem] = Field(description="该分类下的接口列表")


class EndpointCatalog(ApiModel):
    groups: list[EndpointGroup] = Field(description="按分类分组的可调用接口")


class DatabaseStatus(ApiModel):
    connected: bool = Field(description="数据库是否连通")
    backend: str = Field(description="数据库类型（如 postgresql / sqlite）")
    latency_ms: int = Field(default=0, description="探活耗时（毫秒）")
    error: str | None = Field(default=None, description="连接失败原因")


class DataDirStatus(ApiModel):
    path: str = Field(description="数据目录路径")
    used_bytes: int = Field(description="数据目录占用（字节）")
    disk_free_bytes: int = Field(description="磁盘剩余空间（字节）")
    disk_total_bytes: int = Field(description="磁盘总空间（字节）")


class SchedulerStatusView(ApiModel):
    enabled: bool = Field(description="自动报告 / 备份调度器是否启用")
    running: bool = Field(description="调度器是否正在运行")
    report_users: int = Field(description="启用了自动报告的用户数")
    backup_users: int = Field(description="启用了自动备份的用户数")
    next_report_at: str | None = Field(default=None, description="下次自动报告触发时间（ISO 8601）")
    next_backup_at: str | None = Field(default=None, description="下次自动备份触发时间（ISO 8601）")


class SystemStatusView(ApiModel):
    status: str = Field(description="总体状态：ok / degraded")
    version: str = Field(description="服务版本号")
    uptime_seconds: int = Field(description="进程运行时长（秒）")
    database: DatabaseStatus = Field(description="数据库状态")
    data_dir: DataDirStatus = Field(description="数据目录与磁盘占用")
    scheduler: SchedulerStatusView = Field(description="调度器状态")
    registration_enabled: bool = Field(description="当前是否开放注册")


class SystemSettingsView(ApiModel):
    registration_enabled: bool = Field(description="当前是否开放注册")
    env_default: bool = Field(description="环境变量 WORKSPACE_REGISTRATION 的默认值")


class UpdateSystemSettingsRequest(ApiModel):
    registration_enabled: bool | None = Field(
        default=None, description="是否开放注册；必填，持久化到 data/server-settings.json"
    )


class AuditEventView(ApiModel):
    id: str = Field(description="审计事件 id")
    time: str = Field(description="发生时间（ISO 8601）")
    category: str = Field(description="分类：admin 管理员操作 / login 登录失败")
    action: str = Field(description="动作标识，如 user.create / login.failed")
    label: str = Field(description="动作中文说明")
    actor: str = Field(description="操作者用户名")
    target: str = Field(description="操作对象")
    detail: dict[str, Any] = Field(default_factory=dict, description="动作附加信息")
    ip: str = Field(default="", description="来源 IP")


class AuditStats(ApiModel):
    total: int = Field(description="累计审计事件数")
    admin_ops: int = Field(description="管理员操作数量")
    login_failures: int = Field(description="登录失败数量")


class AuditResponse(ApiModel):
    stats: AuditStats = Field(description="累计统计")
    items: list[AuditEventView] = Field(description="审计事件列表（按时间倒序）")


def _label_key(method: str, path: str) -> str:
    if path.startswith(API_PREFIX):
        return f"{method} {path[len(API_PREFIX):]}"
    return f"{method} {path}"


def _allows_null(schema: dict) -> bool:
    if not isinstance(schema, dict):
        return True
    if schema.get("type") == "null":
        return True
    schema_type = schema.get("type")
    if isinstance(schema_type, list) and "null" in schema_type:
        return True
    for key in ("anyOf", "oneOf"):
        options = schema.get(key) or []
        if any(isinstance(item, dict) and item.get("type") == "null" for item in options):
            return True
    return False


def _sample_schema(schema: dict, components: dict, *, depth: int = 0) -> Any:
    """按 OpenAPI schema 生成请求体 JSON 骨架，用于接口调试预填。"""
    if depth > 6 or not isinstance(schema, dict):
        return None
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        target = components.get(name)
        return _sample_schema(target, components, depth=depth + 1) if target else {}
    for key in ("anyOf", "oneOf"):
        options = schema.get(key) or []
        non_null = [
            option
            for option in options
            if not (isinstance(option, dict) and option.get("type") == "null")
        ]
        if non_null:
            return _sample_schema(non_null[0], components, depth=depth + 1)
        if options:
            return None
    if "allOf" in schema:
        merged: dict[str, Any] = {}
        for item in schema["allOf"]:
            sample = _sample_schema(item, components, depth=depth + 1)
            if isinstance(sample, dict):
                merged.update(sample)
        return merged
    if "const" in schema:
        return schema["const"]
    if "default" in schema:
        return schema["default"]
    if "example" in schema:
        return schema["example"]
    if schema.get("enum"):
        return schema["enum"][0]
    schema_type = schema.get("type")
    if isinstance(schema_type, list):
        non_null_types = [item for item in schema_type if item != "null"]
        schema_type = non_null_types[0] if non_null_types else "null"
    if schema_type == "object" or "properties" in schema:
        properties = schema.get("properties") or {}
        required = set(schema.get("required") or [])
        result: dict[str, Any] = {}
        for name, prop in properties.items():
            if not isinstance(prop, dict):
                result[name] = None
            elif name not in required and _allows_null(prop) and "default" not in prop and "example" not in prop:
                result[name] = None
            else:
                result[name] = _sample_schema(prop, components, depth=depth + 1)
        return result
    if schema_type == "array":
        items = schema.get("items") or {}
        return [_sample_schema(items, components, depth=depth + 1)] if schema.get("minItems") else []
    if schema_type == "string":
        if schema.get("format") == "date":
            return "2026-01-01"
        if schema.get("format") == "date-time":
            return "2026-01-01T00:00:00Z"
        if r"\d{4}-\d{2}-\d{2}" in (schema.get("pattern") or ""):
            return "2026-01-01"
        if (schema.get("minLength") or 0) >= 1:
            return "示例"
        return ""
    if schema_type == "integer":
        return int(schema["minimum"]) if "minimum" in schema else 0
    if schema_type == "number":
        return 0
    if schema_type == "boolean":
        return False
    return None


def _resolve_schema(schema: dict, components: dict) -> dict:
    if isinstance(schema, dict) and "$ref" in schema:
        return components.get(schema["$ref"].rsplit("/", 1)[-1], {})
    return schema if isinstance(schema, dict) else {}


def _body_info(operation: dict, components: dict) -> tuple[str, str | None, list[str]]:
    request_body = operation.get("requestBody") or {}
    content = request_body.get("content") or {}
    if "application/json" in content:
        schema = content["application/json"].get("schema") or {}
        sample = _sample_schema(schema, components)
        if sample is not None:
            return "json", json.dumps(sample, ensure_ascii=False, indent=2), []
    if "multipart/form-data" in content:
        schema = _resolve_schema(
            content["multipart/form-data"].get("schema") or {}, components
        )
        fields = list((schema.get("properties") or {}).keys()) or ["file"]
        return "multipart", None, fields
    return "none", None, []


def _query_info(operation: dict) -> tuple[list[EndpointQueryParam], str]:
    specs: list[EndpointQueryParam] = []
    for param in operation.get("parameters") or []:
        if param.get("in") != "query":
            continue
        schema = param.get("schema") or {}
        default = schema.get("default")
        default_text = None
        if default is not None:
            if isinstance(default, bool):
                default_text = "true" if default else "false"
            else:
                default_text = str(default)
        specs.append(
            EndpointQueryParam(
                name=param.get("name", ""),
                required=bool(param.get("required")),
                default=default_text,
                description=param.get("description"),
            )
        )
    suggested: list[str] = []
    for item in specs:
        if item.name == "confirm":
            suggested.append("confirm=true")
        elif item.required and item.default is None:
            suggested.append(f"{item.name}=")
    return specs, "&".join(suggested)


def build_endpoint_catalog(openapi: dict) -> list[EndpointGroup]:
    components = (openapi.get("components") or {}).get("schemas") or {}
    grouped: dict[str, list[EndpointItem]] = {}
    for path, operations in openapi.get("paths", {}).items():
        if not path.startswith(ALLOWED_CALL_PREFIXES):
            continue
        path_params = re.findall(r"{([^}]+)}", path)
        for raw_method, operation in operations.items():
            method = raw_method.upper()
            if method not in METHODS:
                continue
            tag = (operation.get("tags") or ["other"])[0]
            body_kind, body_template, file_fields = _body_info(operation, components)
            query_params, suggested_query = _query_info(operation)
            grouped.setdefault(tag, []).append(
                EndpointItem(
                    method=method,
                    path=path,
                    label=ENDPOINT_LABELS.get(
                        _label_key(method, path), operation.get("summary") or path
                    ),
                    path_params=path_params,
                    body_kind=body_kind,
                    body_template=body_template,
                    query_params=query_params,
                    file_fields=file_fields,
                    suggested_query=suggested_query,
                )
            )
    keys = [key for key in CATEGORY_ORDER if key in grouped]
    keys += [key for key in grouped if key not in CATEGORY_ORDER]
    return [
        EndpointGroup(
            key=key,
            label=CATEGORY_LABELS.get(key, key),
            items=grouped[key],
        )
        for key in keys
    ]


async def require_admin(
    identity: Identity = Depends(current_identity),
) -> Identity:
    if not identity.is_admin:
        raise ApiError(403, "FORBIDDEN", "需要管理员权限")
    return identity


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _row(
    user: User,
    *,
    token_count: int = 0,
    session_count: int = 0,
    activity: dict[str, str] | None = None,
) -> UserRow:
    last_active = isoformat(user.last_login_at)
    live = (activity or {}).get(user.username)
    if live and (last_active is None or live > last_active):
        last_active = live
    return UserRow(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        disabled=user.disabled,
        created_at=isoformat(user.created_at) or "",
        last_login_at=isoformat(user.last_login_at),
        last_active_at=last_active,
        api_token_count=token_count,
        session_count=session_count,
    )


@router.get("/users", response_model=list[UserRow], summary="查询用户列表")
async def list_users(
    _: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> list[UserRow]:
    """管理员查看全部用户，含角色、停用状态、创建 / 最近登录 / 最近活跃时间、API 令牌数与有效会话数。"""
    users = await session.scalars(select(User).order_by(User.created_at.asc()))
    token_rows = await session.execute(
        select(ApiToken.user_id, func.count())
        .where(ApiToken.revoked.is_(False))
        .group_by(ApiToken.user_id)
    )
    token_counts = {user_id: count for user_id, count in token_rows.all()}
    session_rows = await session.execute(
        select(UserSession.user_id, UserSession.expires_at)
    )
    now = utcnow()
    session_counts: dict[str, int] = {}
    for user_id, expires_at in session_rows.all():
        if expires_at is None:
            continue
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at > now:
            session_counts[user_id] = session_counts.get(user_id, 0) + 1
    activity = audit.last_active()
    return [
        _row(
            user,
            token_count=token_counts.get(user.id, 0),
            session_count=session_counts.get(user.id, 0),
            activity=activity,
        )
        for user in users
    ]


@router.post("/users", response_model=UserRow, summary="创建用户")
async def create_user(
    payload: CreateUserRequest,
    request: Request,
    identity: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> UserRow:
    """管理员创建用户 `{username, password, displayName?, role?}`，角色为 `admin` 或 `member`；密码规则同注册；写入管理员操作审计。"""
    user = await auth.register(
        session, payload.username, payload.password, payload.display_name
    )
    if payload.role in {"admin", "member"}:
        user.role = payload.role
    admin_audit.add_event(
        session,
        category="admin",
        action="user.create",
        actor=identity.username,
        target=user.username,
        detail={"role": user.role},
        ip=_client_ip(request),
    )
    await session.commit()
    return _row(user)


@router.patch("/users/{user_id}", response_model=UserRow, summary="更新用户")
async def update_user(
    user_id: str,
    payload: UpdateUserRequest,
    request: Request,
    identity: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> UserRow:
    """修改显示名称、角色或停用状态；不能停用或降级当前登录账号。停用用户会同时注销其全部会话；各项变更写入管理员操作审计。"""
    user = await session.get(User, user_id)
    if user is None:
        raise ApiError.not_found()
    if user.username == identity.username and (
        payload.disabled is True or payload.role == "member"
    ):
        raise ApiError.bad_request("不能停用或降级当前登录账号")
    old_display = user.display_name
    old_role = user.role
    old_disabled = user.disabled
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()[:64] or user.username
    if payload.role in {"admin", "member"}:
        user.role = payload.role
    if payload.disabled is not None:
        user.disabled = payload.disabled
    if payload.disabled is True and not old_disabled:
        await auth.logout_all(session, user)
    if user.display_name != old_display:
        admin_audit.add_event(
            session,
            category="admin",
            action="user.update_profile",
            actor=identity.username,
            target=user.username,
            detail={"from": old_display, "to": user.display_name},
            ip=_client_ip(request),
        )
    if user.role != old_role:
        admin_audit.add_event(
            session,
            category="admin",
            action="user.role",
            actor=identity.username,
            target=user.username,
            detail={"from": old_role, "to": user.role},
            ip=_client_ip(request),
        )
    if user.disabled != old_disabled:
        admin_audit.add_event(
            session,
            category="admin",
            action="user.disable" if user.disabled else "user.enable",
            actor=identity.username,
            target=user.username,
            detail={"sessionsRevoked": bool(user.disabled)},
            ip=_client_ip(request),
        )
    await session.commit()
    return _row(user)


@router.post("/users/{user_id}/reset-password", status_code=204, summary="重置用户密码")
async def reset_password(
    user_id: str,
    payload: ResetPasswordRequest,
    request: Request,
    identity: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """管理员设置新密码并注销该用户全部会话；密码需 10–128 位且包含字母与数字。"""
    user = await session.get(User, user_id)
    if user is None:
        raise ApiError.not_found()
    auth.validate_password(payload.password)
    user.password_hash = auth.hash_password(payload.password)
    await auth.logout_all(session, user)
    admin_audit.add_event(
        session,
        category="admin",
        action="user.reset_password",
        actor=identity.username,
        target=user.username,
        detail={"sessionsRevoked": True},
        ip=_client_ip(request),
    )
    await session.commit()
    return None


@router.post("/users/{user_id}/force-logout", status_code=204, summary="强制用户下线")
async def force_logout(
    user_id: str,
    request: Request,
    identity: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    """注销指定用户的全部登录会话；不能对当前登录账号操作。"""
    user = await session.get(User, user_id)
    if user is None:
        raise ApiError.not_found()
    if user.username == identity.username:
        raise ApiError.bad_request("不能强制下线当前登录账号")
    await auth.logout_all(session, user)
    admin_audit.add_event(
        session,
        category="admin",
        action="user.force_logout",
        actor=identity.username,
        target=user.username,
        ip=_client_ip(request),
    )
    await session.commit()
    return None


@router.post("/users/{user_id}/revoke-tokens", response_model=RevokeTokensResult, summary="吊销用户全部 API 令牌")
async def revoke_user_tokens(
    user_id: str,
    request: Request,
    identity: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> RevokeTokensResult:
    """吊销指定用户全部未吊销的 API 令牌，返回 `{revoked}` 数量。"""
    user = await session.get(User, user_id)
    if user is None:
        raise ApiError.not_found()
    revoked = await auth.revoke_all_api_tokens(session, user)
    admin_audit.add_event(
        session,
        category="admin",
        action="user.revoke_tokens",
        actor=identity.username,
        target=user.username,
        detail={"revoked": revoked},
        ip=_client_ip(request),
    )
    await session.commit()
    return RevokeTokensResult(revoked=revoked)


@router.get("/stats", summary="查询后台统计")
async def stats(
    _: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """返回用户总数 / 管理员数 / 停用数，以及当前进程的请求量、错误数与平均耗时统计。"""
    total = await session.scalar(select(func.count()).select_from(User)) or 0
    disabled = (
        await session.scalar(
            select(func.count()).select_from(User).where(User.disabled.is_(True))
        )
        or 0
    )
    admins = (
        await session.scalar(
            select(func.count()).select_from(User).where(User.role == "admin")
        )
        or 0
    )
    logs = audit.stats()
    return {
        "users": {"total": total, "disabled": disabled, "admins": admins},
        "requests": logs,
    }


@router.get("/status", response_model=SystemStatusView, summary="查询系统运行状态")
async def system_status_endpoint(
    request: Request,
    _: Identity = Depends(require_admin),
) -> SystemStatusView:
    """返回版本、运行时长、数据库连通性、数据目录占用、调度器状态与下次自动报告 / 备份时间等。"""
    return SystemStatusView(**await system_status.snapshot(request.app))


@router.get("/system/settings", response_model=SystemSettingsView, summary="读取系统设置")
async def get_system_settings(
    request: Request,
    _: Identity = Depends(require_admin),
) -> SystemSettingsView:
    """返回服务级设置（当前支持 `registrationEnabled` 注册开关）。"""
    return SystemSettingsView(**server_settings.view(request.app.state.settings))


@router.put("/system/settings", response_model=SystemSettingsView, summary="更新系统设置")
async def update_system_settings(
    payload: UpdateSystemSettingsRequest,
    request: Request,
    identity: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> SystemSettingsView:
    """更新服务级设置并持久化到 `data/server-settings.json`；`registrationEnabled` 必填；写入管理员操作审计。"""
    if payload.registration_enabled is None:
        raise ApiError.bad_request("缺少 registrationEnabled")
    enabled = server_settings.set_registration_enabled(
        request.app.state.settings.data_dir, payload.registration_enabled
    )
    admin_audit.add_event(
        session,
        category="admin",
        action="system.registration",
        actor=identity.username,
        target="system",
        detail={"enabled": enabled},
        ip=_client_ip(request),
    )
    await session.commit()
    return SystemSettingsView(**server_settings.view(request.app.state.settings))


@router.get("/audit", response_model=AuditResponse, summary="查询操作审计")
async def list_audit(
    category: str = Query(default="", description="分类筛选：admin 管理员操作 / login 登录失败，留空全部"),
    q: str = Query(default="", description="按操作者 / 对象 / 动作 / 说明搜索"),
    minutes: int = Query(default=0, description="只看最近 N 分钟，0 表示不限"),
    limit: int = Query(default=200, description="返回条数上限"),
    _: Identity = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> AuditResponse:
    """返回管理员操作与登录失败审计（`category=admin|login`），支持 `q` 搜索、`minutes` 时间窗口与 `limit`，并带累计统计 `stats`。"""
    rows = await admin_audit.list_events(
        session, category=category, query=q, minutes=minutes, limit=limit
    )
    stats_view = await admin_audit.stats(session)
    return AuditResponse(
        stats=AuditStats(**stats_view),
        items=[AuditEventView(**admin_audit.event_view(row)) for row in rows],
    )


@router.get("/logs", summary="查询调用日志")
async def list_logs(
    limit: int = Query(default=200, description="返回条数，范围 1–500"),
    user: str = Query(default="", description="按用户名筛选"),
    path: str = Query(default="", description="按请求路径包含匹配"),
    status: str = Query(default="", description="状态码筛选：具体码值或 error（4xx/5xx）"),
    method: str = Query(default="", description="按 HTTP 方法筛选"),
    minutes: int = Query(default=0, description="只看最近 N 分钟，0 表示不限"),
    min_duration_ms: int = Query(default=0, alias="minDurationMs", description="只看耗时不低于该值（毫秒）的请求"),
    _: Identity = Depends(require_admin),
) -> dict:
    """返回最近调用日志（内存 + 落盘最近 1000 条）与统计；可按 `user/path/status/method/minutes/minDurationMs` 过滤，`status=error` 表示 4xx/5xx，`limit` 最大 500。"""
    return {
        "stats": audit.stats(),
        "items": audit.list_entries(
            limit=min(max(limit, 1), 500),
            username=user,
            path=path,
            status=status,
            method=method,
            minutes=minutes,
            min_duration_ms=min_duration_ms,
        ),
    }


@router.get("/logs/export", summary="导出调用日志")
async def export_logs(
    format: str = Query(default="json", description="导出格式：json 或 csv"),
    user: str = Query(default="", description="按用户名筛选"),
    path: str = Query(default="", description="按请求路径包含匹配"),
    status: str = Query(default="", description="状态码筛选：具体码值或 error（4xx/5xx）"),
    method: str = Query(default="", description="按 HTTP 方法筛选"),
    minutes: int = Query(default=0, description="只看最近 N 分钟，0 表示不限"),
    min_duration_ms: int = Query(default=0, alias="minDurationMs", description="只看耗时不低于该值（毫秒）的请求"),
    _: Identity = Depends(require_admin),
) -> Response:
    """按当前筛选导出调用日志，`format=json`（默认）或 `csv`（带 UTF-8 BOM），返回文件下载。"""
    fmt = format.strip().lower()
    if fmt not in {"json", "csv"}:
        raise ApiError.bad_request("format 只支持 json 或 csv")
    items = audit.list_entries(
        limit=audit.KEEP,
        username=user,
        path=path,
        status=status,
        method=method,
        minutes=minutes,
        min_duration_ms=min_duration_ms,
    )
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    if fmt == "json":
        return Response(
            content=json.dumps(items, ensure_ascii=False, indent=2),
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="workspace-logs-{stamp}.json"'
            },
        )
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    columns = [
        "time",
        "method",
        "path",
        "query",
        "status",
        "duration_ms",
        "username",
        "ip",
        "user_agent",
    ]
    writer.writerow(columns)
    for item in items:
        writer.writerow([item.get(column, "") for column in columns])
    return Response(
        content="\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="workspace-logs-{stamp}.csv"'
        },
    )


@router.get("/endpoints", response_model=EndpointCatalog, summary="查询可调用接口目录")
async def list_endpoints(
    request: Request,
    _: Identity = Depends(require_admin),
) -> EndpointCatalog:
    """按分类整理当前 OpenAPI 中可调用的接口，含中文名称、路径参数、请求体 JSON 骨架、查询参数说明与 multipart 文件字段。"""
    return EndpointCatalog(groups=build_endpoint_catalog(request.app.openapi()))


@router.post("/call", response_model=CallResult, summary="以管理员身份调用自身接口")
async def call_api(
    payload: CallRequest,
    request: Request,
    _: Identity = Depends(require_admin),
) -> CallResult:
    """请求体 `{method, path, body?, files?}`，只允许 `/api/v1/` 与 `/workspace/api/` 前缀；`files: [{field, filename, contentBase64}]` 走 multipart 上传，单文件最大 32MB。"""
    method = payload.method.strip().upper()
    path = payload.path.strip()
    if method not in METHODS:
        raise ApiError.bad_request("method 不支持")
    if not path.startswith("/"):
        raise ApiError.bad_request("path 需以 / 开头")
    if not path.startswith(ALLOWED_CALL_PREFIXES):
        raise ApiError.bad_request("只允许调用工作台自身接口")

    upload_files: list[tuple[str, tuple[str, bytes, str]]] = []
    for item in payload.files:
        try:
            data = base64.b64decode(item.content_base64, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ApiError.bad_request("上传文件内容不是合法 base64") from error
        if len(data) > MAX_CALL_UPLOAD_BYTES:
            raise ApiError.bad_request("上传文件不能超过 32MB")
        filename = item.filename or "upload.bin"
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        upload_files.append((item.field or "file", (filename, data, mime)))

    headers = {"Accept": "application/json"}
    forwarded = ("cookie", "authorization") if upload_files else ("cookie", "authorization", "content-type")
    for name in forwarded:
        value = request.headers.get(name)
        if value:
            headers[name] = value
    if not upload_files and payload.body and "content-type" not in headers:
        headers["content-type"] = "application/json"

    started = time.perf_counter()
    transport = httpx.ASGITransport(app=request.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://internal") as client:
        if upload_files:
            response = await client.request(method, path, headers=headers, files=upload_files)
        else:
            response = await client.request(
                method, path, headers=headers, content=payload.body or None
            )
    duration = int((time.perf_counter() - started) * 1000)

    content_type = response.headers.get("content-type", "")
    body = response.text
    if "json" in content_type:
        try:
            body = json.dumps(response.json(), ensure_ascii=False, indent=2)
        except ValueError:
            pass
    if len(body) > 100_000:
        body = body[:100_000] + chr(10) + "…（响应过大，已截断）"
    return CallResult(
        status=response.status_code,
        duration_ms=duration,
        content_type=content_type,
        body=body,
        headers={
            key: value
            for key, value in response.headers.items()
            if key.lower() in {"content-type", "cache-control", "content-length"}
        },
    )
