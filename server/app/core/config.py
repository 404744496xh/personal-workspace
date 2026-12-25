"""运行配置。全部来自环境变量，密钥不落库、不写日志。"""

from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    database_url: str = Field(
        default="postgresql+asyncpg://workspace:workspace@localhost:5432/workspace",
        validation_alias="DATABASE_URL",
    )
    # 留空表示关闭鉴权，仅限本机开发；部署时必须设置
    workspace_token: str = Field(default="", validation_alias="WORKSPACE_TOKEN")
    workspace_owner: str = Field(default="xiahan", validation_alias="WORKSPACE_OWNER")
    api_prefix: str = "/api/v1"

    # OpenAI 兼容接口，报告、AI 导入、文档润色共用
    ai_base_url: str = Field(default="", validation_alias="AI_BASE_URL")
    ai_model: str = Field(default="", validation_alias="AI_MODEL")
    ai_api_key: str = Field(default="", validation_alias="AI_API_KEY")
    ai_timeout_seconds: float = Field(default=120, validation_alias="AI_TIMEOUT_SECONDS")

    # 上传图片、技能包、备份的落盘目录
    data_dir: str = Field(default="data", validation_alias="WORKSPACE_DATA_DIR")

    # 附件对象存储：local 本地磁盘；s3 使用 S3 兼容服务（MinIO / 阿里云 OSS）
    storage_backend: str = Field(default="local", validation_alias="STORAGE_BACKEND")
    s3_endpoint: str = Field(default="", validation_alias="S3_ENDPOINT")
    # 浏览器访问对象存储的地址；留空复用 S3_ENDPOINT
    s3_public_endpoint: str = Field(default="", validation_alias="S3_PUBLIC_ENDPOINT")
    s3_access_key: str = Field(default="", validation_alias="S3_ACCESS_KEY")
    s3_secret_key: str = Field(default="", validation_alias="S3_SECRET_KEY")
    s3_bucket: str = Field(default="personal-workspace", validation_alias="S3_BUCKET")
    s3_region: str = Field(default="us-east-1", validation_alias="S3_REGION")
    s3_force_path_style: bool = Field(default=True, validation_alias="S3_FORCE_PATH_STYLE")
    s3_presign_expires: int = Field(default=900, validation_alias="S3_PRESIGN_EXPIRES")
    # 预签名上传完成令牌的 HMAC 密钥；留空回落到 WORKSPACE_TOKEN
    upload_signing_key: str = Field(default="", validation_alias="UPLOAD_SIGNING_KEY")

    # 内置技能（repo-wiki、archify）对所有账号只读可见，不落库、不按用户复制
    builtin_skills_enabled: bool = Field(
        default=True, validation_alias="BUILTIN_SKILLS_ENABLED"
    )
    # 工作台技能源目录；留空时用仓库根目录的 skills/
    builtin_skills_dir: str = Field(default="", validation_alias="BUILTIN_SKILLS_DIR")
    # 对外可访问的根地址，用于拼图片 URL，例如 https://workbench.example.com
    public_base_url: str = Field(default="", validation_alias="PUBLIC_BASE_URL")

    # 开放注册开关；关掉后只有已有账号能登录
    registration_enabled: bool = Field(default=True, validation_alias="WORKSPACE_REGISTRATION")

    # 自动报告调度，测试环境默认关闭
    auto_report_enabled: bool = Field(default=True, validation_alias="AUTO_REPORT_ENABLED")

    # 异步任务：单机默认内嵌一个 worker；多实例时关掉并单独跑 python -m app.worker
    worker_enabled: bool = Field(default=True, validation_alias="WORKER_ENABLED")
    worker_poll_seconds: float = Field(
        default=1.0, validation_alias="WORKER_POLL_SECONDS"
    )

    # 本机 Git 同步：允许从项目属性里的本地文件夹执行 git log，仅独立服务使用
    local_git_enabled: bool = Field(default=True, validation_alias="LOCAL_GIT_ENABLED")
    # git 可执行文件；默认 git，进程 PATH 找不到时按注册表 PATH / 常见安装目录探测
    git_binary: str = Field(
        default="git", validation_alias=AliasChoices("GIT_BINARY", "GIT_EXECUTABLE")
    )

    # 项目架构生成：archify 技能目录与 node 可执行文件；留空时按常见路径探测
    archify_dir: str = Field(default="", validation_alias="ARCHIFY_DIR")
    node_binary: str = Field(default="node", validation_alias="NODE_BINARY")
    # 单次生成最多出几个业务域文档，避免成本失控
    wiki_max_domains: int = Field(
        default=8,
        validation_alias=AliasChoices("WIKI_MAX_DOMAINS", "WIKI_MAX_MODULES"),
    )
    # archify 的仓库证据校验在 3.2.0 的 Windows 上会崩，默认关闭；修好后可打开
    wiki_repo_evidence: bool = Field(default=False, validation_alias="WIKI_REPO_EVIDENCE")


@lru_cache
def get_settings() -> Settings:
    return Settings()
