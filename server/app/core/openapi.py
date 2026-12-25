"""OpenAPI / Swagger 文档增强。

- 应用级说明：认证方式、字段命名、错误结构、删除确认、分页与文件上传。
- 统一标签分组与中文描述，Swagger UI 按业务域折叠展示。
- 把 FastAPI 默认的 422 校验响应改写为实际返回的 400 错误结构；
  受保护接口统一补充 401（管理后台补充 403）。
"""

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from app.core.schemas import ErrorResponse

HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
PROTECTED_PREFIXES = ("/api/v1/", "/workspace/api/", "/attachments/", "/uploads/", "/admin/api/")
PUBLIC_OPERATIONS = {
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/healthz"),
}
ERROR_REF = {"$ref": "#/components/schemas/ErrorResponse"}

API_DESCRIPTION = """
自托管个人工作台后端。浏览器页面与 MCP Agent 共用同一套 JSON 接口。

### 认证
- **个人 API 令牌**：请求头 `Authorization: Bearer pat_xxx`；在 `/auth/tokens` 创建，只显示一次。
- **登录会话**：登录成功后写入 `workspace_session` Cookie；浏览器页面与 `/workspace/api/*` 使用。
- 兼容部署配置的 `WORKSPACE_TOKEN`：以 `Bearer` 或 Cookie 方式提交，身份映射为 `WORKSPACE_OWNER`。
- 未登录、令牌失效或会话过期统一返回 `401 UNAUTHORIZED`。

### 字段约定
- 请求与响应 JSON 一律使用 **camelCase**；服务端内部使用 snake_case 并通过 Pydantic 别名转换。
- 时间使用 ISO 8601 字符串（UTC）。
- 删除类接口必须带查询参数 `?confirm=true`，否则返回 `400`。
- 列表接口的分页参数为 `page`（从 1 开始）与 `size`。

### 错误结构
所有业务错误与参数校验错误都返回同一种结构：

```json
{ "error": { "code": "BAD_REQUEST", "message": "具体原因" } }
```

常见 `code`：`BAD_REQUEST`、`UNAUTHORIZED`、`FORBIDDEN`、`NOT_FOUND`、`CONFLICT`、
`BAD_CREDENTIALS`、`TOO_MANY_ATTEMPTS`、`REGISTRATION_CLOSED`、`ACCOUNT_DISABLED`、
`PAYLOAD_TOO_LARGE`、`BUILTIN_SKILL`、`AI_UNAVAILABLE`、`AI_TIMEOUT`、`AI_ERROR`。

### 响应头
每个响应都带 `X-Request-ID`（客户端传入合法值会透传，否则服务端生成 16 位十六进制 ID）。

### 媒体与附件
- 附件访问地址 `GET /attachments/{attachment_id}` 与历史 `GET /uploads/{filename}` 不带 `/api/v1` 前缀，便于在 Markdown 正文中直接引用。
- 大文件优先使用预签名直传：`POST /api/v1/attachments/presign` → PUT 到对象存储 → `POST /api/v1/attachments/complete`。

### 页面接口
- `/workspace/api/*` 为页面网关：承载设置、报告模板、AI 摘要 / 导入 / 报告生成与旧报告别名。
- `/admin/api/*` 仅管理员可访问（角色 `admin`）。
- `/docs` 为本文档页面，`/redoc` 为 ReDoc 视图。
""".strip()

OPENAPI_TAGS = [
    {
        "name": "auth",
        "description": "注册、登录、登出、个人资料、密码修改与个人 API 令牌管理。",
    },
    {
        "name": "projects",
        "description": "项目生命周期、阶段历史、环境 / 变量 / 默认鉴权、模块改名、仓库、AGENTS.md 与 Git 历史同步。",
    },
    {
        "name": "todos",
        "description": "待办事项：分页查询、循环任务、完成 / 不用处理与导入。",
    },
    {
        "name": "notes",
        "description": "应用文档：增删改查、模板、AI 润色（ai-edit）、AI 摘要与文本拆分导入。",
    },
    {
        "name": "notebook",
        "description": "学习笔记与学习图：文件夹树、条目移动、ZIP / Markdown / Excalidraw 导入导出。",
    },
    {
        "name": "diagrams",
        "description": "Excalidraw 图（应用图与学习图）的增删改查。",
    },
    {
        "name": "wiki",
        "description": "项目 Wiki：架构图 / 流程图 / 状态图与说明文档，支持全量 / 增量生成、任务进度、中断、失败页重试。",
    },
    {
        "name": "commands",
        "description": "快捷命令（命令片段、分类、关联项目与标签）。",
    },
    {
        "name": "apis",
        "description": "API 调试：请求保存、代理发送、发送历史、Swagger 导入同步与对话式 AI 助手。",
    },
    {
        "name": "skills",
        "description": "Skill 包管理：ZIP 导入导出、文件读取、项目关联；内置技能对所有账号只读可见。",
    },
    {
        "name": "search",
        "description": "全局搜索：待办、项目、命令、文档、图、API 请求。",
    },
    {
        "name": "changes",
        "description": "增量变更同步：待办、项目、文档的写入日志，按 seq 游标拉取。",
    },
    {
        "name": "backup",
        "description": "用户数据备份导出 / 导入、服务器端备份快照（手动 / 自动 / 恢复前）与本地文件夹打包。",
    },
    {
        "name": "attachments",
        "description": "附件上传、预签名直传、文本抽取状态与按 owner 鉴权的读取。",
    },
    {
        "name": "images",
        "description": "旧图片上传兼容入口（文件同样进入附件表与内容寻址存储）。",
    },
    {
        "name": "rag",
        "description": "检索索引：分块统计与全量重建（当前使用纯 Python BM25）。",
    },
    {
        "name": "toolbox",
        "description": "工具箱服务端能力：调用本机 Windows OCR 识别截图文字，不上传云端。",
    },
    {
        "name": "vault",
        "description": "端到端加密保险箱：只存取密文、密钥包裹头与元数据，不参与搜索 / AI / 备份。",
    },
    {
        "name": "workspace-page",
        "description": "页面网关 `/workspace/api`：用户设置、报告默认值、AI 连接测试、笔记模板、AI 摘要 / 导入与报告生成。",
    },
    {
        "name": "legacy",
        "description": "兼容旧客户端保留的入口，新代码请使用页面网关或 `/api/v1` 对应接口。",
    },
    {
        "name": "admin",
        "description": "管理后台接口（仅管理员）：用户管理、系统状态、系统设置、调用日志、操作审计与在线调接口。",
    },
    {
        "name": "health",
        "description": "健康检查与运行状态。",
    },
]


def _error_schema() -> tuple[dict, dict]:
    schema = ErrorResponse.model_json_schema(ref_template="#/components/schemas/{model}")
    defs = schema.pop("$defs", {})
    return schema, defs


def _error_response(description: str) -> dict:
    return {
        "description": description,
        "content": {"application/json": {"schema": ERROR_REF}},
    }


def _sort_responses(responses: dict) -> dict:
    def key(item: tuple[str, dict]) -> tuple[int, int, str]:
        status = item[0]
        if status.isdigit():
            return (0, int(status), status)
        return (1, 0, status)

    return dict(sorted(responses.items(), key=key))


def install_openapi(app: FastAPI) -> None:
    """为应用安装带中文说明与统一错误结构的 OpenAPI 生成器。"""

    def custom_openapi() -> dict:
        if app.openapi_schema:
            return app.openapi_schema
        schema = get_openapi(
            title=app.title,
            version=app.version,
            description=app.description,
            routes=app.routes,
            tags=app.openapi_tags,
        )
        components = schema.setdefault("components", {})
        schemas = components.setdefault("schemas", {})
        error_schema, defs = _error_schema()
        schemas.update(defs)
        schemas["ErrorResponse"] = error_schema
        components["securitySchemes"] = {
            "BearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "PAT",
                "description": "个人 API 令牌（pat_ 前缀），或部署配置的 WORKSPACE_TOKEN。",
            },
            "SessionCookie": {
                "type": "apiKey",
                "in": "cookie",
                "name": "workspace_session",
                "description": "浏览器登录后写入的会话 Cookie。",
            },
        }
        schema.setdefault("servers", [{"url": "/", "description": "当前服务"}])

        for path, operations in schema.get("paths", {}).items():
            for method, operation in operations.items():
                if method not in HTTP_METHODS or not isinstance(operation, dict):
                    continue
                responses = operation.setdefault("responses", {})
                # 参数校验失败在统一异常处理器里返回 400，不是 FastAPI 默认的 422
                validation = responses.pop("422", None)
                if validation is not None and "400" not in responses:
                    responses["400"] = _error_response(
                        "请求参数校验失败或业务校验未通过（字段缺失、格式错误、缺少 confirm=true 等）"
                    )
                protected = path.startswith(PROTECTED_PREFIXES)
                if protected and (method.upper(), path) not in PUBLIC_OPERATIONS:
                    operation["security"] = [{"BearerAuth": []}, {"SessionCookie": []}]
                    responses.setdefault(
                        "401",
                        _error_response("未登录、令牌无效或会话过期"),
                    )
                else:
                    operation["security"] = []
                if path.startswith("/admin/api/"):
                    responses.setdefault(
                        "403",
                        _error_response("需要管理员权限"),
                    )
                operation["responses"] = _sort_responses(responses)

        app.openapi_schema = schema
        return schema

    app.openapi = custom_openapi  # type: ignore[method-assign]
