import json

from app.core.ai import AiClient
from app.core.config import Settings
from app.modules.apis import ai_assistant
from tests.helpers import PREFIX, project_payload


def chat_payload(messages=None, **context_overrides):
    context = {
        "title": "创建用户",
        "project": "工作台",
        "environment": "开发环境",
        "method": "POST",
        "url": "https://dev.example.com/api/users",
        "bodyType": "json",
        "body": '{"name":"旧名字"}',
        "params": [{"key": "debug", "value": "1", "enabled": True}],
        "headers": [
            {"key": "Authorization", "value": "Bearer super-secret", "enabled": True},
            {"key": "X-Trace-Id", "value": "trace-1", "enabled": True},
        ],
        "response": None,
    }
    context.update(context_overrides)
    return {
        "messages": messages
        or [{"role": "user", "content": "帮我写创建用户的 JSON 请求体"}],
        "context": context,
    }


async def test_api_ai_chat_returns_suggestion_and_masks_secrets(client, monkeypatch):
    captured = {}

    async def fake_chat(self, messages, *, temperature=0):
        captured["messages"] = messages
        return (
            "```json\n"
            + json.dumps(
                {
                    "reply": "已生成创建用户请求体",
                    "suggestion": {
                        "bodyType": "json",
                        "body": {"name": "张三", "email": "zhangsan@example.com"},
                        "headers": [{"key": "Content-Type", "value": "application/json"}],
                    },
                },
                ensure_ascii=False,
            )
            + "\n```"
        )

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    response = await client.post(
        f"{PREFIX}/apis/ai/chat", json=chat_payload()
    )
    assert response.status_code == 200
    body = response.json()
    assert body["reply"] == "已生成创建用户请求体"
    suggestion = body["suggestion"]
    assert suggestion["bodyType"] == "json"
    assert json.loads(suggestion["body"]) == {
        "name": "张三",
        "email": "zhangsan@example.com",
    }
    assert suggestion["headers"] == [
        {
            "key": "Content-Type",
            "value": "application/json",
            "enabled": True,
            "description": "",
        }
    ]

    messages = captured["messages"]
    assert messages[0]["role"] == "system"
    system_prompt = messages[0]["content"]
    assert "Bearer super-secret" not in system_prompt
    assert "trace-1" in system_prompt
    assert messages[-1] == {"role": "user", "content": "帮我写创建用户的 JSON 请求体"}


async def test_api_ai_chat_masks_body_secrets_and_restores_suggestions(client, monkeypatch):
    captured = {}

    async def fake_chat(self, messages, *, temperature=0):
        captured["system"] = messages[0]["content"]
        return json.dumps(
            {
                "reply": "已更新",
                "suggestion": {
                    "body": {
                        "name": "新名字",
                        "password": "***",
                        "access_token": "***",
                    }
                },
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    response = await client.post(
        f"{PREFIX}/apis/ai/chat",
        json=chat_payload(
            body=json.dumps(
                {
                    "name": "旧名字",
                    "password": "old-secret",
                    "access_token": "body-token",
                },
                ensure_ascii=False,
            ),
            response={
                "statusCode": 200,
                "statusText": "OK",
                "durationMs": 10,
                "headers": [],
                "body": json.dumps({"refresh_token": "resp-secret"}),
            },
        ),
    )
    assert response.status_code == 200
    system_prompt = captured["system"]
    assert "old-secret" not in system_prompt
    assert "body-token" not in system_prompt
    assert "resp-secret" not in system_prompt
    restored = json.loads(response.json()["suggestion"]["body"])
    assert restored == {
        "name": "新名字",
        "password": "old-secret",
        "access_token": "body-token",
    }


async def test_api_ai_chat_falls_back_to_plain_text(client, monkeypatch):
    async def fake_chat(self, messages, *, temperature=0):
        return "抱歉，需要你补充接口支持的字段。"

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    response = await client.post(
        f"{PREFIX}/apis/ai/chat",
        json=chat_payload(messages=[{"role": "user", "content": "解释一下"}]),
    )
    assert response.status_code == 200
    assert response.json() == {
        "reply": "抱歉，需要你补充接口支持的字段。",
        "suggestion": None,
    }


async def test_api_ai_chat_parses_partial_suggestion_and_drops_invalid_fields(
    client, monkeypatch
):
    async def fake_chat(self, messages, *, temperature=0):
        return json.dumps(
            {
                "reply": "已补全参数",
                "suggestion": {
                    "method": "BREW",
                    "url": "https://dev.example.com/api/users",
                    "params": [
                        {"key": "page", "value": "1"},
                        {"key": " ", "value": ""},
                    ],
                    "headers": "invalid",
                    "bodyType": "form-data",
                    "body": 123,
                },
            },
            ensure_ascii=False,
        )

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    response = await client.post(
        f"{PREFIX}/apis/ai/chat", json=chat_payload()
    )
    assert response.status_code == 200
    suggestion = response.json()["suggestion"]
    assert suggestion == {
        "method": None,
        "url": "https://dev.example.com/api/users",
        "params": [
            {"key": "page", "value": "1", "enabled": True, "description": ""}
        ],
        "headers": None,
        "bodyType": None,
        "body": None,
    }


async def test_api_ai_chat_validates_conversation_and_config(client, monkeypatch):
    bad_role = await client.post(
        f"{PREFIX}/apis/ai/chat",
        json=chat_payload(messages=[{"role": "assistant", "content": "上一轮"}]),
    )
    assert bad_role.status_code == 400

    blank = await client.post(
        f"{PREFIX}/apis/ai/chat",
        json=chat_payload(messages=[{"role": "user", "content": "   "}]),
    )
    assert blank.status_code == 400

    monkeypatch.setattr(
        ai_assistant,
        "get_settings",
        lambda: Settings(
            database_url="sqlite+aiosqlite://",
            workspace_token="test-token",
            workspace_owner="tester",
        ),
    )
    unavailable = await client.post(
        f"{PREFIX}/apis/ai/chat", json=chat_payload()
    )
    assert unavailable.status_code == 503
    assert unavailable.json()["error"]["code"] == "AI_UNAVAILABLE"


async def test_api_ai_chat_includes_project_docs_env_and_form_fields(client, monkeypatch):
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(
                title="工作台",
                environments=[
                    {
                        "name": "开发环境",
                        "url": "https://dev.example.com",
                        "auth": {"type": "bearer", "token": "env-secret-token"},
                    }
                ],
            ),
        )
    ).json()
    request = (
        await client.post(
            f"{PREFIX}/apis",
            json={
                "title": "创建用户",
                "project": project["name"],
                "method": "POST",
                "url": "/api/users/",
                "bodyType": "json",
                "body": '{"name":""}',
                "params": [
                    {
                        "key": "debug",
                        "value": "1",
                        "enabled": True,
                        "description": "调试开关",
                    }
                ],
                "headers": [
                    {
                        "key": "X-Trace-Id",
                        "value": "trace-1",
                        "enabled": True,
                        "description": "追踪标识",
                    }
                ],
                "docs": {
                    "description": "接口说明-XYZ",
                    "parameters": [
                        {
                            "name": "debug",
                            "location": "query",
                            "type": "boolean",
                            "required": False,
                            "description": "调试开关",
                        }
                    ],
                    "body": {
                        "contentType": "application/json",
                        "description": "",
                        "fields": [
                            {
                                "name": "email",
                                "type": "string",
                                "required": True,
                                "description": "邮箱字段说明",
                            }
                        ],
                    },
                    "responses": [{"status": "200", "description": "成功"}],
                },
            },
        )
    ).json()
    captured: dict[str, str] = {}

    async def fake_chat(self, messages, *, temperature=0):  # noqa: ARG002
        captured["system"] = messages[0]["content"]
        return "好的"

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    response = await client.post(
        f"{PREFIX}/apis/ai/chat",
        json=chat_payload(
            project="工作台",
            projectName=project["name"],
            requestName=request["name"],
            environment="开发环境",
            authType="environment",
            formFields=[
                {
                    "key": "avatar",
                    "value": "file-token",
                    "enabled": True,
                    "kind": "file",
                    "description": "头像文件",
                },
                {
                    "key": "password",
                    "value": "form-secret",
                    "enabled": True,
                    "kind": "text",
                    "description": "口令",
                },
            ],
            headers=[
                {
                    "key": "X-Trace-Id",
                    "value": "trace-1",
                    "enabled": True,
                    "description": "追踪标识",
                }
            ],
        ),
    )
    assert response.status_code == 200
    prompt = captured["system"]
    assert "接口说明-XYZ" in prompt
    assert "邮箱字段说明" in prompt
    assert "调试开关" in prompt
    assert "追踪标识" in prompt
    assert "头像文件" in prompt
    assert "https://dev.example.com" in prompt
    assert "env-secret-token" not in prompt
    assert "form-secret" not in prompt
    assert "***" in prompt


async def test_api_ai_chat_matches_project_api_docs_or_falls_back_to_index(client, monkeypatch):
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="培训系统"),
        )
    ).json()
    await client.post(
        f"{PREFIX}/apis",
        json={
            "title": "用户详情",
            "project": project["name"],
            "method": "GET",
            "url": "/api/users/{id}/",
            "docs": {
                "description": "用户详情文档",
                "parameters": [],
                "responses": [{"status": "200", "description": "成功"}],
            },
        },
    )
    prompts: list[str] = []

    async def fake_chat(self, messages, *, temperature=0):  # noqa: ARG002
        prompts.append(messages[0]["content"])
        return "好的"

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    matched = await client.post(
        f"{PREFIX}/apis/ai/chat",
        json=chat_payload(
            project="培训系统",
            projectName=project["name"],
            method="GET",
            url="{{baseUrl}}/api/users/42",
        ),
    )
    assert matched.status_code == 200
    assert "用户详情文档" in prompts[-1]

    unmatched = await client.post(
        f"{PREFIX}/apis/ai/chat",
        json=chat_payload(
            project="培训系统",
            projectName=project["name"],
            title="完全无关",
            method="GET",
            url="https://dev.example.com/unknown/path",
        ),
    )
    assert unmatched.status_code == 200
    assert "endpointIndex" in prompts[-1]
    assert "GET /api/users/{id}/" in prompts[-1]
