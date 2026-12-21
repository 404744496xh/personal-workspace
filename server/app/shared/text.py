"""纯文本处理工具，避免序列化层和业务层互相依赖。"""

import re

EXCERPT_LIMIT = 220

_TABLE_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$")
_HR_LINE = re.compile(r"^\s*(?:[-*_]\s*){3,}$")
_QUOTE_MARKER = re.compile(r"^\s*(?:>\s*)+")
_HEADING_MARKER = re.compile(r"^\s{0,3}#{1,6}\s+")
_LIST_MARKER = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
_INLINE_EMPHASIS = re.compile(r"[*_`~]+")


def _strip_markdown_lines(content: str) -> str:
    lines: list[str] = []
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or _TABLE_SEPARATOR.match(line) or _HR_LINE.match(line):
            continue
        line = _QUOTE_MARKER.sub("", line)
        line = _HEADING_MARKER.sub("", line)
        line = _LIST_MARKER.sub("", line)
        # 表格行去掉竖线后按普通文字拼接，避免摘要里露出 |---|---| 结构
        line = line.replace("|", " ")
        line = _INLINE_EMPHASIS.sub(" ", line)
        lines.append(line)
    return " ".join(lines)


def excerpt_of(content: str) -> str:
    text = re.sub(r"```.*?```", " ", content, flags=re.S)
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"</?[A-Za-z][^>]*>", " ", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = _strip_markdown_lines(text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > EXCERPT_LIMIT:
        return text[:EXCERPT_LIMIT] + "…"
    return text


def normalize_source(value: str | None) -> str:
    return "AGENT" if (value or "").strip().upper() == "AGENT" else "USER"
