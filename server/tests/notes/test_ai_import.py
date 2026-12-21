from datetime import UTC, date, datetime

from app.core.ai import AiClient
from app.modules.notes import ai_import
from app.modules.notes.ai_import import NameMatcher
from tests.helpers import PREFIX, note_payload, project_payload, todo_payload


def test_matcher_handles_generic_suffix_and_containment():
    matcher = NameMatcher(["培训", "考试&调研", "课程"], True)
    assert matcher.match("培训机构") == "培训"
    assert matcher.match("培训管理") == "培训"
    assert matcher.match("编辑考试") == "考试&调研"
    assert matcher.match("考试详情") == "考试&调研"
    assert matcher.match("课程列表") == "课程"


def test_matcher_keeps_unknown_module():
    matcher = NameMatcher(["培训"], True)
    assert matcher.match("讲师库") == "讲师库"


def test_matcher_content_fallback_picks_business_term():
    matcher = NameMatcher(["培训", "考试&调研"], True)
    assert matcher.match_content("讲师级别无法自定义", "考试发布后调整选项") == "考试&调研"


def test_canonicalize_prefers_target_project():
    class Row:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class Project:
        def __init__(self, name, title, modules):
            self.name = name
            self.title = title
            self.modules = modules

    row = ai_import.AiImportRow(
        project="别的项目",
        module="",
        title="讲师库新增内部讲师",
        detail="讲师级别没有办法自定义",
        created_at=None,
        reporter="",
    )
    target = Project("p1", "讲师库管理", ["讲师库"])
    result = ai_import._canonicalize([row], [target], target)
    assert result[0].project == "讲师库管理"
    # 模块为空时按标题补到最贴近的已有模块
    assert result[0].module == "讲师库"


def test_parse_rows_accepts_chinese_aliases():
    payload = (
        '[{"项目":"","模块":"","待办标题":"修复登录超时","描述":"偶发",'
        '"创建日期":"2026/11/9 08:30","提出人":"张三"}]'
    )
    rows = ai_import._parse_rows(payload, [], None)
    assert len(rows) == 1
    assert rows[0].title == "修复登录超时"
    assert rows[0].detail == "偶发"
    assert rows[0].reporter == "张三"
    assert rows[0].created_at is not None


def test_yearless_date_uses_current_year():
    normalized = ai_import._normalize_created("7月14日")
    assert normalized is not None
    parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00")).astimezone()
    assert parsed.year == date.today().year
    assert (parsed.month, parsed.day) == (7, 14)


def test_iso_with_offset_is_kept():
    normalized = ai_import._normalize_created("2026-11-09T08:30:00+08:00")
    assert normalized is not None
    parsed = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    assert parsed.astimezone(UTC).hour == 0


async def test_note_ai_edit_and_summary_include_workspace_context(client, monkeypatch):
    project = (
        await client.post(
            f"{PREFIX}/projects",
            json=project_payload(
                title="讲师库管理",
                modules=["讲师库"],
                note="先看现有分类",
            ),
        )
    ).json()
    todo = (
        await client.post(
            f"{PREFIX}/todos",
            json=todo_payload(
                title="新增内部讲师",
                detail="讲师级别无法自定义",
                project=project["name"],
                module="讲师库",
            ),
        )
    ).json()
    note = (
        await client.post(
            f"{PREFIX}/notes",
            json=note_payload(
                title="需求文档",
                content="正文",
                project=project["name"],
                module="讲师库",
                tags=["需求"],
                todos=[todo["name"]],
            ),
        )
    ).json()
    captured: list[str] = []

    async def fake_chat(self, messages, *, temperature=0):  # noqa: ARG002
        captured.append(messages[-1]["content"])
        return "摘要内容" if "摘要" in messages[0]["content"] else "改写后的正文"

    monkeypatch.setattr(AiClient, "chat", fake_chat)
    edited = await client.post(
        f"{PREFIX}/notes/ai-edit",
        json={
            "title": "需求文档",
            "content": "正文",
            "instruction": "结合关联待办补充",
            "note": note["name"],
        },
    )
    assert edited.status_code == 200
    edit_prompt = captured[-1]
    assert "讲师库管理" in edit_prompt
    assert "先看现有分类" in edit_prompt
    assert "所属模块：讲师库" in edit_prompt
    assert "标签：需求" in edit_prompt
    assert "关联待办" in edit_prompt
    assert "新增内部讲师" in edit_prompt
    assert "讲师级别无法自定义" in edit_prompt

    summarized = await client.post(
        "/workspace/api/note-summary",
        json={"title": "需求文档", "content": "正文", "note": note["name"]},
    )
    assert summarized.status_code == 200
    summary_prompt = captured[-1]
    assert "讲师库管理" in summary_prompt
    assert "所属模块：讲师库" in summary_prompt
    assert "先看现有分类" in summary_prompt
