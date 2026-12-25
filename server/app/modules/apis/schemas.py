from pydantic import ConfigDict, Field, field_validator, model_serializer

from app.core.schemas import ApiModel
from app.modules.projects.schemas import normalize_swagger_url

METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
BODY_TYPES = ("none", "json", "text", "form-data")
AUTH_TYPES = ("none", "environment", "bearer", "basic", "apiKey")
AUTH_LOCATIONS = ("header", "query")
FORM_FIELD_KINDS = ("text", "file")


def normalize_method(value: str) -> str:
    method = value.strip().upper()
    if method not in METHODS:
        raise ValueError("不支持的请求方法")
    return method


def normalize_body_type(value: str) -> str:
    body_type = value.strip().lower()
    if body_type not in BODY_TYPES:
        raise ValueError("不支持的请求体类型")
    return body_type


def normalize_auth_type(value: str) -> str:
    text = value.strip()
    lowered = text.lower()
    if lowered in ("", "none"):
        return "none"
    if lowered in ("environment", "env", "inherit"):
        return "environment"
    if lowered == "bearer":
        return "bearer"
    if lowered == "basic":
        return "basic"
    if lowered in ("apikey", "api_key"):
        return "apiKey"
    raise ValueError("不支持的认证方式")


def normalize_auth_location(value: str) -> str:
    location = value.strip().lower()
    if location not in AUTH_LOCATIONS:
        raise ValueError("API Key 位置只能是 header 或 query")
    return location


class KeyValueItem(ApiModel):
    key: str = Field(default="", max_length=256, description="键名 / 参数名")
    value: str = Field(default="", max_length=8000, description="值；可包含 {{变量}} 模板（由前端 / MCP 解析）")
    enabled: bool = Field(default=True, description="是否启用该项")
    description: str = Field(default="", max_length=4000, description="参数说明（Swagger 导入时保存）")
    # 仅 params 使用：path 表示 URL 路径占位符 {name} 的取值，其余按查询参数处理
    location: str = Field(
        default="",
        max_length=16,
        description="仅 params 使用：path 表示 URL 路径参数 {key}，不拼接查询串；其他值按查询参数处理",
    )

    @model_serializer(mode="wrap")
    def serialize_model(self, handler):
        data = handler(self)
        # 普通参数不输出该字段，保持既有接口响应结构不变
        if not self.location:
            data.pop("location", None)
        return data


class ApiAuthConfig(ApiModel):
    type: str = Field(
        default="none",
        max_length=16,
        description="认证方式：none / environment（跟随环境默认鉴权）/ bearer / basic / apiKey",
    )
    token: str = Field(default="", max_length=4000, description="Bearer Token，可含 {{变量}}")
    username: str = Field(default="", max_length=256, description="Basic Auth 用户名")
    password: str = Field(default="", max_length=512, description="Basic Auth 密码")
    key: str = Field(default="", max_length=256, description="API Key 的键名")
    value: str = Field(default="", max_length=4000, description="API Key 的值，可含 {{变量}}")
    location: str = Field(default="header", max_length=10, description="API Key 位置：header / query")

    @field_validator("type")
    @classmethod
    def validate_type(cls, value: str) -> str:
        return normalize_auth_type(value)

    @field_validator("location")
    @classmethod
    def validate_location(cls, value: str) -> str:
        return normalize_auth_location(value)

    @field_validator("token", "username", "password", "key", "value")
    @classmethod
    def strip_field(cls, value: str) -> str:
        return value.strip()


class ApiFormField(ApiModel):
    key: str = Field(default="", max_length=256, description="表单字段名")
    value: str = Field(default="", max_length=8000, description="字段值；文件字段保存文件名")
    enabled: bool = Field(default=True, description="是否启用该字段")
    kind: str = Field(default="text", max_length=10, description="字段类型：text 文本 / file 文件")
    description: str = Field(default="", max_length=4000, description="字段说明（Swagger 导入时保存）")

    @field_validator("kind")
    @classmethod
    def validate_kind(cls, value: str) -> str:
        kind = value.strip().lower()
        if kind not in FORM_FIELD_KINDS:
            raise ValueError("表单字段类型只能是 text 或 file")
        return kind


class ApiDocParam(ApiModel):
    name: str = Field(default="", max_length=256, description="参数名")
    location: str = Field(default="", max_length=32, description="参数位置：path / query / header / cookie")
    type: str = Field(default="", max_length=128, description="参数类型")
    required: bool = Field(default=False, description="是否必填")
    description: str = Field(default="", max_length=8000, description="参数说明，保留 Swagger 里的 Markdown 原文")
    default: str = Field(default="", max_length=1000, description="默认值")
    enum: list[str] = Field(default_factory=list, max_length=50, description="可选取值列表")
    example: str = Field(default="", max_length=1000, description="示例值")


class ApiDocField(ApiModel):
    name: str = Field(default="", max_length=256, description="字段名")
    type: str = Field(default="", max_length=128, description="字段类型")
    required: bool = Field(default=False, description="是否必填")
    description: str = Field(default="", max_length=8000, description="字段说明，保留 Swagger 里的 Markdown 原文")
    default: str = Field(default="", max_length=1000, description="默认值")
    enum: list[str] = Field(default_factory=list, max_length=50, description="可选取值列表")
    example: str = Field(default="", max_length=1000, description="示例值")


class ApiDocBody(ApiModel):
    content_type: str = Field(default="", max_length=128, description="请求体 Content-Type")
    description: str = Field(default="", max_length=8000, description="请求体说明，保留 Markdown 原文")
    example: str = Field(default="", max_length=8000, description="请求体示例（显式示例优先，否则按 Schema 生成）")
    fields: list[ApiDocField] = Field(default_factory=list, max_length=200, description="请求体字段列表（嵌套对象 / 数组已展开）")


class ApiDocResponse(ApiModel):
    status: str = Field(default="", max_length=32, description="HTTP 状态码")
    description: str = Field(default="", max_length=8000, description="响应说明，保留 Markdown 原文")
    content_type: str = Field(default="", max_length=128, description="响应 Content-Type")
    example: str = Field(default="", max_length=8000, description="响应示例")
    fields: list[ApiDocField] = Field(default_factory=list, max_length=200, description="响应字段列表")


class ApiRequestDocs(ApiModel):
    description: str = Field(default="", max_length=8000, description="接口说明")
    parameters: list[ApiDocParam] = Field(default_factory=list, max_length=200, description="接口参数列表")
    body: ApiDocBody | None = Field(default=None, description="请求体说明")
    responses: list[ApiDocResponse] = Field(default_factory=list, max_length=30, description="响应说明列表")


class ApiRequestSummaryView(ApiModel):
    name: str = Field(description="请求唯一标识")
    title: str = Field(description="请求标题")
    project: str | None = Field(default=None, description="关联项目的 name")
    group_name: str | None = Field(default=None, description="请求分组名称（最多 32）")
    method: str = Field(description="HTTP 方法")
    url: str = Field(description="请求 URL（可含 {{baseUrl}} / {{变量}}）")
    environment: str | None = Field(default=None, description="默认使用的项目环境名称")
    source: str = Field(default="MANUAL", description="来源：MANUAL 手动创建 / SWAGGER 导入")
    source_order: int | None = Field(
        default=None, description="Swagger 文档中的接口顺序（从 0 开始；手动创建为空）"
    )
    updated_at: str = Field(description="最近更新时间（ISO 8601）")


class ApiRequestView(ApiRequestSummaryView):
    params: list[KeyValueItem] = Field(description="参数列表（查询参数或 location=path 的路径参数）")
    headers: list[KeyValueItem] = Field(description="请求头列表")
    body_type: str = Field(description="请求体类型：none / json / text / form-data")
    body: str = Field(description="请求体内容")
    form_fields: list[ApiFormField] = Field(default_factory=list, description="FormData 字段列表")
    auth: ApiAuthConfig = Field(default_factory=ApiAuthConfig, description="认证配置")
    docs: ApiRequestDocs = Field(default_factory=ApiRequestDocs, description="Swagger 接口文档")


class ApiRequestPayload(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "上传附件",
                "project": "培训系统",
                "groupName": "用户",
                "environment": "开发环境",
                "method": "POST",
                "url": "{{baseUrl}}/api/upload",
                "params": [{"key": "page", "value": "1", "enabled": True}],
                "headers": [{"key": "X-Tenant", "value": "{{tenant}}", "enabled": True}],
                "bodyType": "form-data",
                "body": "",
                "formFields": [
                    {"key": "title", "value": "demo", "enabled": True, "kind": "text"},
                    {"key": "file", "value": "avatar.png", "enabled": True, "kind": "file"},
                ],
                "auth": {
                    "type": "environment",
                    "token": "",
                    "username": "",
                    "password": "",
                    "key": "",
                    "value": "",
                    "location": "header",
                },
            }
        }
    )

    title: str = Field(min_length=1, max_length=200, description="请求标题，必填，最长 200")
    project: str | None = Field(default=None, max_length=64, description="关联项目的 name")
    group_name: str | None = Field(
        default=None, max_length=32, description="请求分组名称；仅在关联项目后保存，保存时去首尾空白"
    )
    environment: str | None = Field(
        default=None, max_length=32, description="默认使用的项目环境名称；仅在关联项目后保存"
    )
    method: str = Field(default="GET", max_length=10, description="HTTP 方法：GET/POST/PUT/PATCH/DELETE/HEAD/OPTIONS")
    url: str = Field(min_length=1, max_length=4096, description="请求 URL，必填，可含 {{baseUrl}} 与 {{变量}}")
    params: list[KeyValueItem] = Field(default_factory=list, max_length=50, description="参数列表，最多 50 项")
    headers: list[KeyValueItem] = Field(default_factory=list, max_length=50, description="请求头列表，最多 50 项")
    body_type: str = Field(default="none", max_length=16, description="请求体类型：none / json / text / form-data")
    body: str = Field(default="", max_length=200_000, description="请求体内容，最长 200000 字符")
    form_fields: list[ApiFormField] = Field(default_factory=list, max_length=50, description="FormData 字段列表，最多 50 项")
    auth: ApiAuthConfig = Field(default_factory=ApiAuthConfig, description="认证配置，默认跟随环境")
    # 不传 docs（旧客户端 / MCP 局部更新）时保留已有文档
    docs: ApiRequestDocs | None = Field(
        default=None, description="Swagger 接口文档；不传时保留已有 docs（仅更新请求配置时使用）"
    )

    @field_validator("title", "url")
    @classmethod
    def strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("不能为空")
        return stripped

    @field_validator("project", "environment", "group_name")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("method")
    @classmethod
    def validate_method(cls, value: str) -> str:
        return normalize_method(value)

    @field_validator("body_type")
    @classmethod
    def validate_body_type(cls, value: str) -> str:
        return normalize_body_type(value)


class ApiHistorySnapshot(ApiModel):
    project: str | None = Field(default=None, max_length=64, description="关联项目的 name")
    request_name: str | None = Field(default=None, max_length=64, description="保存的请求 name")
    title: str = Field(default="", max_length=200, description="请求标题")
    environment: str | None = Field(default=None, max_length=32, description="环境名称")
    group_name: str | None = Field(default=None, max_length=32, description="请求分组")
    method: str = Field(default="GET", max_length=10, description="HTTP 方法")
    url: str = Field(default="", max_length=4096, description="请求 URL（原始模板）")
    params: list[KeyValueItem] = Field(default_factory=list, max_length=50, description="参数列表")
    headers: list[KeyValueItem] = Field(default_factory=list, max_length=50, description="请求头列表")
    body_type: str = Field(default="none", max_length=16, description="请求体类型")
    body: str = Field(default="", max_length=200_000, description="请求体内容")
    form_fields: list[ApiFormField] = Field(default_factory=list, max_length=50, description="FormData 字段列表")
    auth: ApiAuthConfig = Field(default_factory=ApiAuthConfig, description="认证配置")

    @field_validator("method")
    @classmethod
    def validate_method(cls, value: str) -> str:
        return normalize_method(value)

    @field_validator("body_type")
    @classmethod
    def validate_body_type(cls, value: str) -> str:
        return normalize_body_type(value)


class ApiUploadFile(ApiModel):
    key: str = Field(min_length=1, max_length=256, description="multipart 文件字段名")
    filename: str = Field(default="file", max_length=255, description="上传文件名")
    content_type: str = Field(default="application/octet-stream", max_length=128, description="文件 MIME 类型")
    data_base64: str = Field(default="", max_length=30_000_000, description="文件内容的 base64 编码（上限约 30MB 字符）")


class ApiSendRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "method": "GET",
                "url": "https://dev.example.com/api/users?page=1",
                "params": [{"key": "page", "value": "1", "enabled": True}],
                "headers": [{"key": "Authorization", "value": "Bearer dev-token", "enabled": True}],
                "bodyType": "none",
                "body": "",
                "skipHistory": False,
            }
        }
    )

    method: str = Field(default="GET", max_length=10, description="HTTP 方法：GET/POST/PUT/PATCH/DELETE/HEAD/OPTIONS")
    url: str = Field(min_length=1, max_length=4096, description="已解析变量的完整 http(s) URL")
    params: list[KeyValueItem] = Field(
        default_factory=list, max_length=50, description="参数列表；location=path 的项替换 URL 中的 {key} 占位符"
    )
    headers: list[KeyValueItem] = Field(default_factory=list, max_length=50, description="请求头列表")
    body_type: str = Field(default="none", max_length=16, description="请求体类型：none / json / text / form-data")
    body: str = Field(default="", max_length=200_000, description="请求体内容（文本 / JSON）")
    form_data: list[KeyValueItem] = Field(default_factory=list, max_length=100, description="FormData 文本字段列表")
    files: list[ApiUploadFile] = Field(default_factory=list, max_length=20, description="FormData 文件列表，最多 20 个")
    snapshot: ApiHistorySnapshot | None = Field(
        default=None, description="请求快照；写入发送历史时用于恢复编辑状态（不保存文件内容）"
    )
    skip_history: bool = Field(
        default=False, description="为 true 时成功或失败都不写入发送历史（自动登录 / 刷新 Token 调用使用）"
    )

    @field_validator("url")
    @classmethod
    def strip_url(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("URL 不能为空")
        return stripped

    @field_validator("method")
    @classmethod
    def validate_method(cls, value: str) -> str:
        return normalize_method(value)

    @field_validator("body_type")
    @classmethod
    def validate_body_type(cls, value: str) -> str:
        return normalize_body_type(value)


class ApiResponseHeader(ApiModel):
    key: str = Field(description="响应头名称")
    value: str = Field(description="响应头值")


class ApiSendResponse(ApiModel):
    status_code: int = Field(description="HTTP 状态码")
    status_text: str = Field(description="HTTP 状态文本")
    headers: list[ApiResponseHeader] = Field(description="响应头列表")
    body: str = Field(description="响应体文本；二进制响应时为空字符串")
    body_base64: str | None = Field(default=None, description="二进制响应体的 base64 编码（文本响应为 null）")
    size_bytes: int = Field(description="响应体大小（字节，最多按 2MB 截断后计算）")
    duration_ms: int = Field(description="请求耗时（毫秒）")
    truncated: bool = Field(description="响应体是否超过 2MB 被截断")
    url: str = Field(description="实际请求的最终 URL")


class ApiHistorySummaryView(ApiModel):
    name: str = Field(description="历史记录唯一标识")
    project: str | None = Field(default=None, description="关联项目的 name")
    request_name: str | None = Field(default=None, description="保存的请求 name")
    title: str = Field(description="请求标题")
    method: str = Field(description="HTTP 方法")
    url: str = Field(description="请求 URL")
    environment: str | None = Field(default=None, description="环境名称")
    status_code: int | None = Field(default=None, description="响应状态码；请求失败时为 null")
    status_text: str = Field(default="", description="响应状态文本")
    duration_ms: int | None = Field(default=None, description="请求耗时（毫秒）")
    size_bytes: int | None = Field(default=None, description="响应体大小（字节）")
    error: str | None = Field(default=None, description="请求失败原因")
    created_at: str = Field(description="发送时间（ISO 8601）")


class ApiHistoryDetailView(ApiHistorySummaryView):
    snapshot: ApiHistorySnapshot = Field(description="请求快照（参数 / 请求头 / 请求体 / 认证）")


class SwaggerImportRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "project": "培训系统",
                "sourceUrl": "{{baseUrl}}/swagger/?format=openapi",
                "swaggerUrl": "/swagger/?format=openapi",
                "environment": "开发环境",
                "sync": True,
            }
        }
    )

    project: str = Field(min_length=1, max_length=64, description="目标项目的 name，必填")
    source_url: str | None = Field(
        default=None, max_length=2048, description="后端拉取 Swagger 的实际地址（可选，可与 content 二选一）"
    )
    # 用户输入的原始 Swagger 地址（可含相对路径），导入成功后保存到项目上
    swagger_url: str | None = Field(
        default=None, max_length=2048, description="原始 Swagger 地址（可为相对路径），导入成功后回写到项目 swaggerUrl"
    )
    content: str | None = Field(
        default=None, max_length=5_000_000, description="直接提供的 OpenAPI / Swagger JSON 文本（最长 5MB）"
    )
    # 拉取 Swagger 时使用的项目环境（默认鉴权 / 自动登录），不提供时按地址前缀匹配
    environment: str | None = Field(
        default=None, max_length=32, description="拉取 Swagger 时复用的项目环境名称（默认鉴权与自动登录）"
    )
    sync: bool = Field(
        default=True,
        description="true 覆盖已存在请求的规格字段 / 分组 / docs、保留环境与认证，并删除文档中已不存在的 SWAGGER 接口；false 只新增并跳过已存在请求，不删除",
    )

    @field_validator("project")
    @classmethod
    def strip_project(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("项目不能为空")
        return stripped

    @field_validator("source_url")
    @classmethod
    def strip_source_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("environment")
    @classmethod
    def strip_environment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("swagger_url")
    @classmethod
    def validate_swagger_url(cls, value: str | None) -> str | None:
        return normalize_swagger_url(value)


class SwaggerImportResponse(ApiModel):
    source_url: str | None = Field(default=None, description="实际使用的 Swagger 来源地址")
    total: int = Field(description="解析出的接口总数")
    created: int = Field(description="新创建的请求数量")
    updated: int = Field(description="规格实际变化并更新的请求数量")
    skipped: int = Field(description="未变化或已存在而跳过的请求数量")
    removed: int = Field(default=0, description="文档中已不存在而被删除的 SWAGGER 导入请求数量")
    removed_names: list[str] = Field(
        default_factory=list,
        description="本次删除的 SWAGGER 导入请求 name 列表",
    )
    created_names: list[str] = Field(
        default_factory=list,
        description="本次新建的请求 name 列表（按文档顺序）",
    )
    updated_names: list[str] = Field(
        default_factory=list,
        description="本次规格或文档实际变化并更新的已有请求 name 列表",
    )


class ApiAiMessage(ApiModel):
    role: str = Field(max_length=16, description="消息角色：user / assistant")
    content: str = Field(min_length=1, max_length=12_000, description="消息文本，最长 12000 字符")

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        role = value.strip().lower()
        if role not in ("user", "assistant"):
            raise ValueError("消息角色只能是 user 或 assistant")
        return role


class ApiAiResponseContext(ApiModel):
    status_code: int | None = Field(default=None, description="上次响应状态码")
    status_text: str = Field(default="", max_length=200, description="响应状态文本")
    duration_ms: int | None = Field(default=None, description="上次请求耗时（毫秒）")
    error: str = Field(default="", max_length=2000, description="上次请求失败原因")
    body: str = Field(default="", max_length=50_000, description="上次响应体")
    headers: list[KeyValueItem] = Field(default_factory=list, max_length=50, description="上次响应头")


class ApiAiRequestContext(ApiModel):
    title: str = Field(default="", max_length=200, description="当前请求标题")
    project: str = Field(default="", max_length=200, description="项目展示标题（可为空）")
    # 项目内部标识（Project.name）；project 是展示标题，保留用于兼容旧客户端
    project_name: str = Field(default="", max_length=64, description="项目 name（后端据此补齐环境与文档上下文）")
    # 当前保存的请求 name，用于后端补齐该请求的 Swagger 文档
    request_name: str = Field(default="", max_length=64, description="当前保存的请求 name（补齐该请求的 docs）")
    environment: str = Field(default="", max_length=64, description="当前选择的项目环境名称")
    auth_type: str = Field(default="none", max_length=16, description="当前认证方式")
    method: str = Field(default="GET", max_length=10, description="当前请求方法")
    url: str = Field(default="", max_length=4096, description="当前请求 URL")
    body_type: str = Field(default="none", max_length=16, description="当前请求体类型")
    body: str = Field(default="", max_length=50_000, description="当前请求体")
    form_fields: list[ApiFormField] = Field(default_factory=list, max_length=50, description="当前 FormData 字段")
    params: list[KeyValueItem] = Field(default_factory=list, max_length=50, description="当前参数列表")
    headers: list[KeyValueItem] = Field(default_factory=list, max_length=50, description="当前请求头列表")
    response: ApiAiResponseContext | None = Field(default=None, description="上次响应上下文")


class ApiAiChatRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "messages": [{"role": "user", "content": "帮我写创建用户的 JSON 请求体"}],
                "context": {
                    "title": "创建用户",
                    "project": "培训系统",
                    "projectName": "project_xxx",
                    "environment": "开发环境",
                    "method": "POST",
                    "url": "{{baseUrl}}/api/users",
                    "bodyType": "json",
                },
            }
        }
    )

    messages: list[ApiAiMessage] = Field(min_length=1, max_length=30, description="对话消息列表，最多 30 条（服务端取最近 20 条），最后一条必须是用户消息")
    context: ApiAiRequestContext = Field(default_factory=ApiAiRequestContext, description="当前编辑器上下文")


class ApiAiSuggestion(ApiModel):
    method: str | None = Field(default=None, description="建议修改的方法（不变为 null）")
    url: str | None = Field(default=None, description="建议修改的 URL（不变为 null）")
    params: list[KeyValueItem] | None = Field(default=None, description="建议的完整参数列表（不变为 null）")
    headers: list[KeyValueItem] | None = Field(default=None, description="建议的完整请求头列表（不变为 null）")
    body_type: str | None = Field(default=None, description="建议的请求体类型：json / text / none")
    body: str | None = Field(default=None, description="建议的请求体内容")


class ApiAiChatResponse(ApiModel):
    reply: str = Field(description="AI 回复文本")
    suggestion: ApiAiSuggestion | None = Field(default=None, description="可应用到当前请求的修改建议（无建议为 null）")
