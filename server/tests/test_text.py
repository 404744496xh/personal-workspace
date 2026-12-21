from app.shared.text import excerpt_of


def test_excerpt_strips_markdown_table():
    content = (
        "# 2026-12-07 ~ 2026-12-13 工作周报\n\n"
        "| 项目名称 | 阶段目标 | 本周计划与实际 |\n"
        "| --- | :---: | ---: |\n"
        "| 纳诺培训系统 | 稳定运行 | 完成 5 项优化 |\n"
    )
    excerpt = excerpt_of(content)

    assert "|" not in excerpt
    assert "---" not in excerpt
    assert "#" not in excerpt
    assert "纳诺培训系统" in excerpt
    assert "完成 5 项优化" in excerpt


def test_excerpt_strips_html_line_breaks_and_tags():
    content = "计划<br />实际：完成 5 项<span>优化</span>"
    excerpt = excerpt_of(content)

    assert "<" not in excerpt and ">" not in excerpt
    assert "计划" in excerpt and "实际：完成 5 项" in excerpt
    assert "优化" in excerpt


def test_excerpt_strips_lists_quotes_and_inline_markdown():
    content = "## 重点\n\n> 引用内容\n\n- **第一条** 事项\n1. [链接](https://example.com)\n\n---\n"
    excerpt = excerpt_of(content)

    assert "重点" in excerpt
    assert "引用内容" in excerpt
    assert "第一条" in excerpt
    assert "链接" in excerpt
    assert "**" not in excerpt
    assert "https://" not in excerpt
    assert "#" not in excerpt and ">" not in excerpt


def test_excerpt_truncates_long_content():
    excerpt = excerpt_of("很长" * 200)

    assert excerpt.endswith("…")
    assert len(excerpt) <= 221
