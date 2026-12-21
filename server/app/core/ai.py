"""OpenAI 兼容的对话客户端。

报告、AI 导入、文档润色、连接测试都走同一个接口。
配置优先取用户设置（SettingsService），没有再用环境变量。
"""

import time
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import ApiError
from app.modules.settings.schemas import AiModelConfig

MISSING_CONFIG_MESSAGE = "请先在设置里配置 AI 接口（Base URL、模型、API Key）"


class AiClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str,
        *,
        timeout_seconds: float = 80,
    ) -> None:
        self.base_url = (base_url or "").strip()
        self.model = (model or "").strip()
        self.api_key = (api_key or "").strip()
        self.timeout = timeout_seconds

    @classmethod
    def from_settings_row(
        cls, row: dict[str, Any] | None, env: Settings
    ) -> "AiClient":
        """用户设置优先；用户没配时回落到环境变量。"""
        data = row or {}
        return cls(
            data.get("ai_base_url") or env.ai_base_url,
            data.get("ai_model") or env.ai_model,
            data.get("ai_api_key") or env.ai_api_key,
            timeout_seconds=env.ai_timeout_seconds,
        )

    @classmethod
    def from_model(cls, model: AiModelConfig, env: Settings) -> "AiClient":
        return cls(
            model.base_url,
            model.model,
            model.api_key,
            timeout_seconds=env.ai_timeout_seconds,
        )

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)

    def _endpoint(self) -> str:
        base = self.base_url.rstrip("/")
        return base if base.endswith("/chat/completions") else f"{base}/chat/completions"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-opencode-session": "personal-workspace",
            "User-Agent": "personal-workspace/0.6",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0,
    ) -> str:
        if not self.configured:
            raise ApiError(503, "AI_UNAVAILABLE", MISSING_CONFIG_MESSAGE)

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self._endpoint(), json=payload, headers=self._headers()
                )
        except httpx.TimeoutException as error:
            raise ApiError(504, "AI_TIMEOUT", "AI 接口超时，请重试") from error
        except httpx.HTTPError as error:
            raise ApiError(502, "AI_ERROR", f"AI 接口调用失败：{error}") from error

        if response.status_code >= 400:
            detail = _upstream_message(response)
            raise ApiError(
                502,
                "AI_ERROR",
                f"AI 接口调用失败（{response.status_code}）：{detail}",
            )
        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise ApiError(502, "AI_BAD_OUTPUT", "AI 接口返回格式不正确") from error
        if not isinstance(content, str) or not content.strip():
            raise ApiError(502, "AI_BAD_OUTPUT", "AI 返回内容为空，请重试")
        return content

    async def test_connection(
        self, base_url: str, model: str, api_key: str
    ) -> dict[str, Any]:
        probe = AiClient(base_url, model, api_key, timeout_seconds=25)
        started = time.monotonic()
        try:
            reply = await probe.chat(
                [{"role": "user", "content": "请只回复 OK 两个字母，不要任何其他内容。"}]
            )
        except ApiError as error:
            if error.code == "AI_TIMEOUT":
                raise ApiError(504, "AI_TIMEOUT", "连接超时（25 秒），请检查接口地址") from error
            raise
        latency = int((time.monotonic() - started) * 1000)
        return {
            "ok": True,
            "model": model,
            "latency_ms": latency,
            "reply": reply.strip()[:200],
        }


def _upstream_message(response: httpx.Response) -> str:
    try:
        body = response.json()
        message = body.get("error", {}).get("message")
        if isinstance(message, str) and message.strip():
            return message.strip()[:500]
    except (ValueError, AttributeError):
        pass
    return (response.text or "").strip()[:500] or "未知错误"
