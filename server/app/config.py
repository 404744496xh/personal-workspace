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


@lru_cache
def get_settings() -> Settings:
    return Settings()
