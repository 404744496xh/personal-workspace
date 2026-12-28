PREFIX = "/api/v1"


def project_payload(**overrides):
    payload = {
        "title": "工作台",
        "modules": ["后端", "前端"],
        "status": "DEV",
        "note": "项目说明",
        "environments": [
            {"name": "开发环境", "url": "https://dev.example.com"},
            {"name": "测试环境", "url": "https://test.example.com"},
            {"name": "生产环境", "url": "https://prod.example.com"},
        ],
        "tags": ["工作"],
    }
    payload.update(overrides)
    return payload


def todo_payload(**overrides):
    payload = {
        "title": "写测试",
        "detail": "覆盖主要分支",
        "priority": "MEDIUM",
        "project": None,
        "module": None,
        "reporter": "小明",
        "dueDate": None,
        "recurrence": "NONE",
    }
    payload.update(overrides)
    return payload


def note_payload(**overrides):
    payload = {
        "title": "文档",
        "content": "正文",
        "tags": [],
        "project": None,
        "module": None,
        "todos": [],
    }
    payload.update(overrides)
    return payload


def diagram_payload(**overrides):
    payload = {
        "title": "架构图",
        "scene": '{"type":"excalidraw","elements":[],"appState":{},"files":{}}',
        "project": None,
        "module": None,
        "todos": [],
    }
    payload.update(overrides)
    return payload
