PREFIX = "/apis/api.workspace.halo.run/v1alpha1"


def project_payload(**overrides):
    payload = {
        "title": "工作台",
        "modules": ["后端", "前端"],
        "status": "DEV",
        "note": "项目说明",
        "links": ["https://example.com"],
        "tags": ["个人"],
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
