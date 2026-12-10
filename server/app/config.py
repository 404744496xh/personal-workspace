"""运行配置。全部来自环境变量，密钥不落库、不写日志。"""

from functools import lru_cache

from pydantic import Field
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
    api_prefix: str = "/apis/api.workspace.halo.run/v1alpha1"

    # OpenAI 兼容接口，报告、AI 导入、文档润色共用
    ai_base_url: str = Field(default="", validation_alias="AI_BASE_URL")
    ai_model: str = Field(default="", validation_alias="AI_MODEL")
    ai_api_key: str = Field(default="", validation_alias="AI_API_KEY")
    ai_timeout_seconds: float = Field(default=120, validation_alias="AI_TIMEOUT_SECONDS")

    # 上传图片、技能包、备份的落盘目录
    data_dir: str = Field(default="data", validation_alias="WORKSPACE_DATA_DIR")
    # 对外可访问的根地址，用于拼图片 URL，例如 https://workbench.example.com
    public_base_url: str = Field(default="", validation_alias="PUBLIC_BASE_URL")

    # 文章功能仍然依赖 Halo：这里配置博客地址和管理员令牌，由本服务代理请求
    halo_base_url: str = Field(default="", validation_alias="HALO_BASE_URL")
    halo_token: str = Field(default="", validation_alias="HALO_TOKEN")

    # 开放注册开关；关掉后只有已有账号能登录
    registration_enabled: bool = Field(default=True, validation_alias="WORKSPACE_REGISTRATION")

    # 自动报告调度，测试环境默认关闭
    auto_report_enabled: bool = Field(default=True, validation_alias="AUTO_REPORT_ENABLED")


@lru_cache
def get_settings() -> Settings:
    return Settings()
