"""项目、项目 Agent 与 Git 历史的对外模型。"""

import re
from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from app.core.schemas import ApiModel

ProjectStatus = Literal[
    "NOT_STARTED", "DEV", "TEST", "RELEASED", "MAINTENANCE", "ARCHIVED", "ACCEPTED"
]

RepoPlatform = Literal["github", "gitlab", "gitee", "bitbucket", "other"]

DEFAULT_ENVIRONMENTS = [
    {"name": "开发环境", "url": ""},
    {"name": "测试环境", "url": ""},
    {"name": "生产环境", "url": ""},
]


def default_environments() -> list[dict]:
    return [
        {
            "name": item["name"],
            "url": item["url"],
            "variables": [],
            "auth": ProjectEnvironmentAuth().model_dump(by_alias=True),
        }
        for item in DEFAULT_ENVIRONMENTS
    ]


ENV_AUTH_TYPES = ("none", "bearer", "basic", "apiKey")
ENV_AUTH_LOCATIONS = ("header", "query")


def normalize_swagger_url(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) > 2048:
        raise ValueError("Swagger 同步地址不能超过 2048 个字符")
    if not text.startswith(("/", "http://", "https://")) and "{{" not in text:
        raise ValueError("Swagger 同步地址需以 / 或 http:// / https:// 开头")
    return text


def normalize_env_auth_type(value: str) -> str:
    text = value.strip()
    lowered = text.lower()
    if lowered in ("", "none"):
        return "none"
    if lowered == "bearer":
        return "bearer"
    if lowered == "basic":
        return "basic"
    if lowered in ("apikey", "api_key"):
        return "apiKey"
    raise ValueError("不支持的鉴权方式")


def normalize_env_auth_location(value: str) -> str:
    location = value.strip().lower()
    if location not in ENV_AUTH_LOCATIONS:
        raise ValueError("API Key 位置只能是 header 或 query")
    return location


class ProjectEnvironmentAutoLogin(ApiModel):
    enabled: bool = Field(default=False, description="是否开启自动获取 Token（仅支持 Bearer 鉴权）")
    login_url: str = Field(
        default="", max_length=4096, description="登录地址，支持相对路径（按环境 URL 拼接）或 http(s) 完整地址"
    )
    login_body: str = Field(
        default="", max_length=20_000, description="登录请求体 JSON 模板，可用环境变量与 {{变量名}}"
    )
    token_path: str = Field(default="access", max_length=200, description="从登录响应 JSON 提取 Token 的字段路径")
    refresh_url: str = Field(
        default="", max_length=4096, description="刷新 Token 地址（可选），支持相对路径或 http(s) 完整地址"
    )
    refresh_body: str = Field(
        default='{"refresh":"{{refreshToken}}"}',
        max_length=20_000,
        description="刷新 Token 请求体 JSON 模板，可用 {{refreshToken}} 与 {{变量}}",
    )
    refresh_token_path: str = Field(
        default="refresh", max_length=200, description="从登录响应提取 refreshToken 的字段路径"
    )

    @field_validator(
        "login_url",
        "login_body",
        "token_path",
        "refresh_url",
        "refresh_body",
        "refresh_token_path",
    )
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("login_url", "refresh_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        if value and not value.startswith(("/", "http://", "https://")):
            raise ValueError("自动获取 Token 的地址需以 / 或 http:// / https:// 开头")
        return value


class ProjectEnvironmentAuth(ApiModel):
    type: str = Field(
        default="none", max_length=16, description="鉴权方式：none / bearer / basic / apiKey（支持大小写归一）"
    )
    token: str = Field(default="", max_length=4000, description="Bearer Token，可含 {{变量}} 模板")
    username: str = Field(default="", max_length=256, description="Basic Auth 用户名")
    password: str = Field(default="", max_length=512, description="Basic Auth 密码")
    key: str = Field(default="", max_length=256, description="API Key 的键名")
    value: str = Field(default="", max_length=4000, description="API Key 的值")
    location: str = Field(default="header", max_length=10, description="API Key 位置：header / query")
    auto_login: ProjectEnvironmentAutoLogin | None = Field(
        default=None, description="自动登录 / 刷新 Token 配置（仅 auth.type=bearer 可用）"
    )

    @field_validator("type")
    @classmethod
    def validate_type(cls, value: str) -> str:
        return normalize_env_auth_type(value)

    @field_validator("location")
    @classmethod
    def validate_location(cls, value: str) -> str:
        return normalize_env_auth_location(value)

    @field_validator("token", "username", "password", "key", "value")
    @classmethod
    def strip_field(cls, value: str) -> str:
        return value.strip()


class ProjectEnvironmentVariable(ApiModel):
    key: str = Field(min_length=1, max_length=64, description="变量名，最长 64，同环境内唯一，不可为空")
    value: str = Field(default="", max_length=2000, description="变量值，最长 2000，可为空")

    @field_validator("key", "value")
    @classmethod
    def strip_value(cls, value: str) -> str:
        return value.strip()

    @field_validator("key")
    @classmethod
    def key_required(cls, value: str) -> str:
        if not value:
            raise ValueError("变量名不能为空")
        return value


class ProjectEnvironment(ApiModel):
    name: str = Field(min_length=1, max_length=32, description="环境名称（项目内唯一），如 开发环境 / 测试环境 / 生产环境")
    url: str = Field(default="", max_length=2000, description="环境 Base URL，留空或以 http(s):// 开头")
    variables: list[ProjectEnvironmentVariable] = Field(
        default_factory=list, max_length=50, description="环境变量列表，最多 50 个"
    )
    auth: ProjectEnvironmentAuth = Field(
        default_factory=ProjectEnvironmentAuth, description="环境默认鉴权配置（API 调试默认继承）"
    )

    @field_validator("name", "url")
    @classmethod
    def strip_value(cls, value: str) -> str:
        return value.strip()

    @field_validator("name")
    @classmethod
    def name_required(cls, value: str) -> str:
        if not value:
            raise ValueError("环境名称不能为空")
        return value


class Repository(ApiModel):
    """项目下的一个代码仓库。localPath 只在独立服务里使用和展示。"""

    id: str = Field(default="", max_length=64, description="仓库 id（服务端生成或导入时提供）")
    name: str = Field(default="", max_length=50, description="仓库展示名称")
    platform: RepoPlatform | None = Field(
        default=None, description="代码托管平台：github / gitlab / gitee / bitbucket / other"
    )
    url: str | None = Field(default=None, max_length=500, description="远程仓库地址")
    branch: str | None = Field(default=None, max_length=100, description="默认分支")
    local_path: str | None = Field(
        default=None, max_length=500, description="本机仓库目录绝对路径（本地 Git 同步 / 项目 Wiki 生成使用）"
    )

    @field_validator("name", "url", "branch", "local_path", mode="before")
    @classmethod
    def strip_optional(cls, value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @field_validator("platform", mode="before")
    @classmethod
    def normalize_platform(cls, value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip().lower()
        return text if text in {"github", "gitlab", "gitee", "bitbucket", "other"} else "other"


class StatusChangeView(ApiModel):
    status: str = Field(description="生命周期状态")
    started_at: str | None = Field(default=None, description="进入该状态的时间（ISO 8601 或日期字符串）")


class ProjectView(ApiModel):
    name: str = Field(description="项目唯一标识（服务端生成，API 路径中使用）")
    title: str = Field(description="项目标题")
    modules: list[str] = Field(description="模块 / 标签列表（用于待办、文档、图的归类）")
    status: str = Field(description="当前生命周期状态：NOT_STARTED / DEV / TEST / RELEASED / MAINTENANCE / ARCHIVED")
    note: str | None = Field(default=None, description="项目说明")
    environments: list[ProjectEnvironment] = Field(default_factory=list, description="环境配置列表")
    swagger_url: str | None = Field(default=None, description="项目保留的 Swagger / OpenAPI 同步地址")
    repos: list[Repository] = Field(default_factory=list, description="关联代码仓库列表")
    tags: list[str] = Field(description="标签列表")
    status_history: list[StatusChangeView] = Field(description="阶段历史（按时间顺序）")
    source: str = Field(description="来源：USER / AGENT / 导入")
    report_excluded: bool = Field(description="是否从报告中排除该项目")


class StatusChangeRequest(ApiModel):
    status: ProjectStatus = Field(description="生命周期状态")
    started_at: str = Field(min_length=1, max_length=40, description="进入该状态的时间（ISO 8601 或日期字符串），必填")


class ProjectUpsertRequest(ApiModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "title": "培训系统",
                "modules": ["考试", "课程"],
                "status": "DEV",
                "note": "Q4 上线",
                "environments": [
                    {
                        "name": "开发环境",
                        "url": "http://localhost:8080",
                        "variables": [{"key": "tenant", "value": "demo"}],
                        "auth": {"type": "bearer", "token": "{{token}}"},
                    }
                ],
                "swaggerUrl": "/swagger/?format=openapi",
                "tags": ["重点"],
            }
        }
    )

    title: str = Field(min_length=1, max_length=200, description="项目标题，必填，最长 200")
    modules: list[str] | None = Field(
        default=None, max_length=20, description="模块 / 标签列表，最多 20 个，单个最长 32 且不能为空"
    )
    status: ProjectStatus | None = Field(
        default=None,
        description="生命周期状态：NOT_STARTED / DEV / TEST / RELEASED / MAINTENANCE / ARCHIVED（ACCEPTED 兼容为 ARCHIVED）",
    )
    status_history: list[StatusChangeRequest] | None = Field(
        default=None, max_length=100, description="阶段历史；传入时最后一项状态必须与 status 一致"
    )
    note: str | None = Field(default=None, max_length=2000, description="项目说明，最长 2000")
    environments: list[ProjectEnvironment] | None = Field(
        default=None, max_length=10, description="环境列表，最多 10 个；不传时自动补充三个默认空环境"
    )
    swagger_url: str | None = Field(
        default=None, max_length=2048, description="Swagger / OpenAPI 同步地址：/ 开头、含 {{变量}} 或 http(s):// 完整地址"
    )
    repos: list[Repository] | None = Field(default=None, max_length=10, description="关联代码仓库列表，最多 10 个")
    tags: list[str] | None = Field(default=None, max_length=10, description="项目标签，最多 10 个，单个最长 32")
    report_excluded: bool | None = Field(default=None, description="是否从 AI 报告中排除该项目")
    owner: str | None = Field(default=None, max_length=64, description="保留字段，服务端以当前登录身份为准")
    source: Literal["USER", "AGENT"] | None = Field(default=None, description="来源：USER / AGENT")

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("标题不能为空")
        return stripped

    @field_validator("modules")
    @classmethod
    def validate_modules(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for module in value:
            if not module.strip():
                raise ValueError("标签不能为空")
            if len(module.strip()) > 32:
                raise ValueError("单个标签不能超过 32 个字符")
        return value

    @field_validator("environments")
    @classmethod
    def validate_environments(
        cls, value: list[ProjectEnvironment] | None
    ) -> list[ProjectEnvironment] | None:
        if value is None:
            return None
        names: set[str] = set()
        for env in value:
            if env.name in names:
                raise ValueError("环境名称不能重复")
            names.add(env.name)
            if env.url and not env.url.startswith(("http://", "https://")):
                raise ValueError("环境 URL 需以 http:// 或 https:// 开头")
            variable_names: set[str] = set()
            for variable in env.variables:
                if variable.key in variable_names:
                    raise ValueError("环境变量名不能重复")
                variable_names.add(variable.key)
            if env.auth.auto_login and env.auth.auto_login.enabled:
                if env.auth.type != "bearer":
                    raise ValueError("自动获取 Token 仅支持 Bearer 鉴权")
                if not env.auth.auto_login.login_url:
                    raise ValueError("自动获取 Token 需要填写登录地址")
        return value

    @field_validator("swagger_url")
    @classmethod
    def validate_swagger_url(cls, value: str | None) -> str | None:
        return normalize_swagger_url(value)

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for tag in value:
            if not tag.strip():
                raise ValueError("标签不能为空")
            if len(tag.strip()) > 32:
                raise ValueError("单个标签不能超过 32 个字符")
        return value


class LocalSyncRequest(ApiModel):
    repo: str = Field(default="", description="仓库 id；不传时使用项目下第一个仓库")
    agents: bool = Field(default=True, description="是否同步 AGENTS.md")
    skills: bool = Field(default=True, description="是否同步仓库内 Skill")


class LocalSyncSkill(ApiModel):
    slug: str = Field(description="同步的 Skill slug")
    title: str = Field(description="同步的 Skill 标题")


class LocalSyncResult(ApiModel):
    agents: bool = Field(default=False, description="是否同步了 AGENTS.md")
    skills: list[LocalSyncSkill] = Field(default_factory=list, description="同步的 Skill 列表")
    warnings: list[str] = Field(default_factory=list, description="同步过程中的警告")
    root: str = Field(default="", description="实际读取的本地目录")


class ModuleRenameRequest(ApiModel):
    # "from" 是 Python 关键字，用别名对外保持一致
    from_module: str = Field(
        alias="from", min_length=1, max_length=32, description="原模块名称（JSON 字段名 from）"
    )
    to: str = Field(min_length=1, max_length=32, description="新模块名称")


class ProjectAgentsView(ApiModel):
    project: str = Field(description="项目 name")
    content: str = Field(description="AGENTS.md 正文；未保存时为空字符串")
    updated_at: str | None = Field(default=None, description="最近更新时间（ISO 8601）")


class ProjectAgentsRequest(ApiModel):
    content: str | None = Field(default=None, max_length=200_000, description="AGENTS.md 正文，最长 200000 字符")


HASH_PATTERN = re.compile(r"^[0-9a-fA-F]{7,64}$")
MAX_COMMITS = 2000


class GitFile(ApiModel):
    path: str = Field(max_length=500, description="变更文件路径")
    status: str = Field(default="M", max_length=8, description="变更类型（M/A/D/R 等）")
    old_path: str | None = Field(default=None, max_length=500, description="重命名前的旧路径（如有）")


class GitBranch(ApiModel):
    name: str = Field(max_length=200, description="分支名")
    remote: bool = Field(default=False, description="是否为远程分支")
    current: bool = Field(default=False, description="是否为当前检出分支")
    tip: str = Field(default="", description="分支最新提交 hash")
    ahead: int = Field(default=0, description="相对上游领先提交数")
    behind: int = Field(default=0, description="相对上游落后提交数")


class GitCommit(ApiModel):
    hash: str = Field(min_length=7, max_length=64, description="提交 hash（7–64 位十六进制）")
    parents: list[str] = Field(default_factory=list, max_length=20, description="父提交 hash 列表")
    author: str = Field(default="", max_length=100, description="提交作者")
    # 允许为空：--oneline 导入没有作者时间，报告里会跳过这些提交
    authored_at: str = Field(
        default="", max_length=40, description="作者时间（带时区偏移的 ISO 8601；--oneline 导入可为空）"
    )
    subject: str = Field(default="", max_length=500, description="提交标题（第一行）")
    body: str = Field(default="", max_length=20000, description="提交正文")
    refs: list[str] = Field(default_factory=list, max_length=50, description="指向该提交的分支 / 标签引用")
    # 只在读取时由服务端按行补上；写入时会被忽略
    repo: str | None = Field(default=None, description="所属仓库 id（读取时服务端补上，写入时忽略）")
    files: list[GitFile] = Field(default_factory=list, max_length=200, description="变更文件列表（最多 200 条）")

    @field_validator("hash")
    @classmethod
    def validate_hash(cls, value: str) -> str:
        value = value.strip().lower()
        if not HASH_PATTERN.fullmatch(value):
            raise ValueError("提交 hash 格式不合法")
        return value

    @field_validator("parents")
    @classmethod
    def validate_parents(cls, value: list[str]) -> list[str]:
        result: list[str] = []
        for item in value:
            parent = item.strip().lower()
            if not HASH_PATTERN.fullmatch(parent):
                raise ValueError("父提交 hash 格式不合法")
            if parent not in result:
                result.append(parent)
        return result

    @field_validator("subject", mode="before")
    @classmethod
    def truncate_subject(cls, value: object) -> str:
        return "" if value is None else str(value).strip()[:500]

    @field_validator("body", mode="before")
    @classmethod
    def truncate_body(cls, value: object) -> str:
        return "" if value is None else str(value).strip()[:20000]

    @field_validator("refs")
    @classmethod
    def normalize_refs(cls, value: list[str]) -> list[str]:
        result: list[str] = []
        for item in value:
            ref = str(item).strip()[:200]
            if ref and ref not in result:
                result.append(ref)
        return result[:50]

    @field_validator("authored_at")
    @classmethod
    def validate_authored_at(cls, value: str) -> str:
        text = value.strip()
        if not text:
            return ""
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError("提交时间格式不合法") from error
        # 和插件一致：必须带时区偏移，否则报告里无法判断属于哪一天
        if parsed.tzinfo is None:
            raise ValueError("提交时间必须带时区偏移")
        return text


class GitRepoSummary(ApiModel):
    id: str = Field(description="仓库 id")
    name: str = Field(description="仓库名称")
    platform: str | None = Field(default=None, description="托管平台")
    url: str | None = Field(default=None, description="远程仓库地址")
    branch: str | None = Field(default=None, description="默认分支")
    local_path: str | None = Field(default=None, description="本机仓库目录")
    imported_at: str | None = Field(default=None, description="该仓库最近一次导入时间")
    commit_count: int = Field(default=0, description="已导入提交数量")
    branches: list[GitBranch] = Field(default_factory=list, description="分支摘要列表")


class GitHistoryView(ApiModel):
    project: str = Field(description="项目 name")
    imported_at: str | None = Field(default=None, description="最近一次导入时间（ISO 8601）")
    commits: list[GitCommit] = Field(default_factory=list, description="提交列表（按作者时间倒序）")
    repos: list[GitRepoSummary] = Field(default_factory=list, description="项目各仓库的 Git 同步摘要")


class GitHistoryRequest(ApiModel):
    # commits 必填：省略时不应该静默清空已有历史（和插件一致）
    commits: list[GitCommit] = Field(max_length=MAX_COMMITS, description="提交列表，最多 2000 条，必填")


class GitSyncRequest(ApiModel):
    repo: str = Field(default="", description="仓库 id；不传时使用项目下第一个仓库")


class GitSyncResult(ApiModel):
    repo: str = Field(description="仓库 id")
    name: str = Field(description="仓库名称")
    commit_count: int = Field(description="本次同步的提交数量")
    imported_at: str | None = Field(default=None, description="本次导入时间（ISO 8601）")
