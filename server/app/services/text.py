"""纯文本处理工具，避免序列化层和业务层互相依赖。"""

import re

EXCERPT_LIMIT = 220


def excerpt_of(content: str) -> str:
    text = re.sub(r"```.*?```", " ", content, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[#>*`~|]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > EXCERPT_LIMIT:
        return text[:EXCERPT_LIMIT] + "…"
    return text


def normalize_source(value: str | None) -> str:
    return "AGENT" if (value or "").strip().upper() == "AGENT" else "USER"
