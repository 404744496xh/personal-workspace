from datetime import UTC, date, datetime

from app.core.ai import AiClient
from app.modules.reports import service as report
from tests.helpers import PREFIX, note_payload, project_payload, todo_payload

PAGE_API = "/workspace/api"


def test_extract_plan_returns_only_plan_section():
    content = (
        "## 一、本周工作总结\n"
        "旧报告正文-不应出现\n\n"
        "## 四、下周工作计划\n"
        "| 重点工作 | 可验收成果 |\n"
        "| 承接新需求 | 上线 |\n\n"
        "## 五、其他\n"
        "不要带上这段\n"
    )
    plan = report._extract_plan(content, ("下周工作计划", "下周计划"))
    assert "下周工作计划" in plan
    assert "承接新需求" in plan
    assert "旧报告正文-不应出现" not in plan
    assert "不要带上这段" not in plan


def test_report_dates_use_local_timezone_and_reject_offsetless_commits():
    moment = datetime(2026, 12, 13, 23, 30, tzinfo=UTC)
    assert report._local_date(moment) == moment.astimezone().date()
    assert report._local_date(moment.replace(tzinfo=None)) == moment.astimezone().date()
    assert report._commit_date({"authoredAt": "2026-12-01T10:00:00"}) is None
    assert (
        report._commit_date({"authoredAt": moment.isoformat()})
        == moment.astimezone().date()
    )


def test_previous_report_titles_for_week_and_month():
    assert report._previous_report_titles("week", date(2026, 12, 14)) == [
        "2026-12-07 ~ 2026-12-13 工作周报",
        "2026-12-07 ~ 2026-12-13 工作回顾",
    ]
    assert report._previous_report_titles("month", date(2026, 1, 1)) == [
        "2025 年 12 月工作月报",
        "2025 年 12 月工作回顾",
    ]


async def test_report_generate_includes_previous_plan_and_skips_study_notes(
    client, monkeypatch
):
    settings = await client.put(
        f"{PAGE_API}/settings",
        json={
            "aiModels": [
                {
                    "id": "a",
                    "name": "A",
                    "baseUrl": "https://a/v1",
                    "model": "model-a",
                    "apiKey": "ka",
                }
            ],
            "currentModelId": "a",
        },
    )
    assert settings.status_code == 200
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(title="培训系统"),
        )
    ).json()
    previous = await client.post(
        f"{PREFIX}/notes",
        json=note_payload(
            title="2026-12-07 ~ 2026-12-13 工作周报",
            content=(
                "## 一、本周工作总结\n"
                "旧报告正文-不应出现\n\n"
                "## 四、下周工作计划\n"
                "| 重点工作 |\n| 承接新需求 |\n"
            ),
            project=project["name"],
        ),
    )
    assert previous.status_code == 200
    study = await client.post(
        f"{PREFIX}/notes",
        json=note_payload(
            title="英语学习",
            content="学习内容-不应出现",
            project=project["name"],
            purpose="study",
        ),
    )
    assert study.status_code == 200
    captured: list[str] = []

    async def fake_chat(self, messages, *, temperature=0):  # noqa: ARG002
        captured.append(messages[-1]["content"])
        return "# 周报\n内容"

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    response = await client.post(
        f"{PAGE_API}/report",
        json={"view": "week", "start": "2026-12-14", "end": "2026-12-20"},
    )
    assert response.status_code == 200
    prompt = captured[-1]
    assert "上一期报告中的下期计划" in prompt
    assert "承接新需求" in prompt
    assert "旧报告正文-不应出现" not in prompt
    assert "学习内容-不应出现" not in prompt
    assert "英语学习" not in prompt


def _project(name: str, title: str, tags: list[str] | None = None, status: str = "MAINTENANCE"):
    from app.modules.projects.models import Project

    return Project(
        name=name,
        owner="tester",
        title=title,
        modules=[],
        status=status,
        status_history=[],
        note=None,
        environments=[],
        tags=["工作"] if tags is None else list(tags),
        source="USER",
    )


def _todo(name: str, title: str, project: str | None = None):
    from app.modules.todos.models import Todo

    return Todo(
        name=name,
        owner="tester",
        title=title,
        detail="",
        priority="MEDIUM",
        project=project,
        completed=False,
        dismissed=False,
        pinned=False,
        recurrence="NONE",
        source="USER",
    )


def test_report_prompt_excludes_report_meta_todos_and_plan_rows():
    meta_project = _project("p-meta", "工作杂项")
    work_project = _project("p-work", "培训系统")
    todos = [
        _todo("t1", "写周报", "p-meta"),
        _todo("t2", "年终总结", "p-meta"),
        _todo("t3", "上线考试模块", "p-work"),
    ]
    previous_plan = (
        "## 四、下周工作计划\n"
        "| 重点工作 | 可验收成果 |\n"
        "|---|---|\n"
        "| 工作杂项-本周周报上报 | 按模板完成周报 |\n"
        "| 工作杂项-年终总结初稿 | 完成初稿 |\n"
        "| 培训系统-上线功能跟踪 | 收集反馈 |\n"
    )
    prompt = report.build_prompt(
        "week",
        date(2026, 12, 14),
        date(2026, 12, 20),
        "张三",
        "",
        todos,
        [meta_project, work_project],
        [],
        [],
        previous_plan,
    )
    assert "写周报" not in prompt
    assert "年终总结" not in prompt
    assert "工作杂项" not in prompt
    assert "上线考试模块" in prompt
    assert "培训系统-上线功能跟踪" in prompt
    assert "本周周报上报" not in prompt
    assert "年终总结初稿" not in prompt


def test_report_prompt_excludes_configured_report_todo_name():
    project = _project("p-meta", "工作杂项")
    todos = [
        _todo("custom-id", "团队例行事务", "p-meta"),
        _todo("t2", "报销差旅", "p-meta"),
    ]
    prompt = report.build_prompt(
        "week",
        date(2026, 12, 14),
        date(2026, 12, 20),
        "张三",
        "",
        todos,
        [project],
        [],
        [],
        excluded_todo_names={"custom-id"},
    )
    assert "团队例行事务" not in prompt
    assert "报销差旅" in prompt


def test_report_prompt_only_includes_work_tagged_projects():
    work_project = _project("p-work", "培训系统")
    study_project = _project("p-study", "学习项目", tags=["学习"])
    personal_project = _project("p-personal", "个人项目", tags=["个人"])
    untagged_project = _project("p-none", "未打标项目", tags=[])
    archived_project = _project("p-archived", "归档项目", status="ARCHIVED")
    todos = [
        _todo("t1", "上线考试模块", "p-work"),
        _todo("t2", "学习 RAG", "p-study"),
        _todo("t3", "写个人脚本", "p-personal"),
        _todo("t4", "未打标杂事", "p-none"),
        _todo("t5", "归档收尾", "p-archived"),
    ]
    prompt = report.build_prompt(
        "week",
        date(2026, 12, 14),
        date(2026, 12, 20),
        "张三",
        "",
        todos,
        [work_project, study_project, personal_project, untagged_project, archived_project],
        [],
        [],
    )
    assert "培训系统" in prompt
    assert "上线考试模块" in prompt
    for excluded_text in (
        "学习项目",
        "学习 RAG",
        "个人项目",
        "写个人脚本",
        "未打标项目",
        "未打标杂事",
        "归档项目",
        "归档收尾",
    ):
        assert excluded_text not in prompt


async def test_report_todo_name_prefers_open_matching_todo(app, client):
    finished = await client.post(
        f"{PREFIX}/todos",
        json=todo_payload(title="写周报", completed=True),
    )
    assert finished.status_code == 200
    current = await client.post(
        f"{PREFIX}/todos",
        json=todo_payload(title="写周报"),
    )
    assert current.status_code == 200
    async with app.state.db.sessionmaker() as session:
        name = await report._report_todo_name(session, "tester", "week", "")
    assert name == current.json()["name"]
