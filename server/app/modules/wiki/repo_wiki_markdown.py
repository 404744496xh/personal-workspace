"""项目架构文档页的极简 Markdown 渲染。"""

from __future__ import annotations

import re
from html import escape, unescape


def _md_inline(text: str) -> str:
    escaped = escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", lambda m: f"<strong>{m.group(1)}</strong>", escaped)
    escaped = re.sub(r"`([^`]+)`", lambda m: f"<code>{m.group(1)}</code>", escaped)
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+)\)",
        lambda m: (
            f'<a href="{m.group(2)}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>'
        ),
        escaped,
    )
    return escaped


TABLE_SEPARATOR_CELL = re.compile(r"^:?-{2,}:?$")


def _split_table_row(line: str) -> list[str]:
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|"):
        text = text[:-1]
    return [cell.strip() for cell in text.split("|")]


def _is_table_separator(line: str) -> bool:
    stripped = line.strip()
    if "-" not in stripped:
        return False
    cells = _split_table_row(stripped)
    return len(cells) >= 2 and all(TABLE_SEPARATOR_CELL.fullmatch(cell) for cell in cells)


def _render_table(header: list[str], rows: list[list[str]]) -> str:
    width = len(header)
    head = "".join(f"<th>{_md_inline(cell)}</th>" for cell in header)
    body_rows: list[str] = []
    for row in rows:
        cells = (row + [""] * width)[:width]
        body_rows.append(
            "<tr>" + "".join(f"<td>{_md_inline(cell)}</td>" for cell in cells) + "</tr>"
        )
    return (
        '<div class="table-wrap"><table>'
        f"<thead><tr>{head}</tr></thead>"
        f'<tbody>{"".join(body_rows)}</tbody></table></div>'
    )


def markdown_to_html(text: str, *, toc: bool = False) -> str:
    """极简 Markdown → HTML：标题、段落、列表、引用、表格、行内代码、代码块。

    toc=True 时给二/三级标题加锚点 id，供右侧大纲跳转。
    """
    lines = (text or "").splitlines()
    out: list[str] = []
    heading_index = 0
    code: list[str] = []
    in_code = False
    list_tag: str | None = None

    def close_list() -> None:
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    index = 0
    while index < len(lines):
        line = lines[index]
        stripped = line.rstrip()
        if stripped.strip().startswith("```"):
            if in_code:
                out.append(f"<pre><code>{escape(chr(10).join(code))}</code></pre>")
                code = []
                in_code = False
            else:
                close_list()
                in_code = True
            index += 1
            continue
        if in_code:
            code.append(line)
            index += 1
            continue
        if not stripped.strip():
            close_list()
            index += 1
            continue
        if stripped.startswith("#"):
            close_list()
            level = min(6, len(stripped) - len(stripped.lstrip("#")))
            label = _md_inline(stripped.lstrip("#").strip())
            if toc and level in (2, 3):
                heading_index += 1
                anchor = f"sec-{heading_index}"
                out.append(f'<h{level} id="{anchor}">{label}</h{level}>')
            else:
                out.append(f"<h{level}>{label}</h{level}>")
            index += 1
            continue
        if stripped.startswith(">"):
            close_list()
            out.append(f"<blockquote>{_md_inline(stripped[1:].strip())}</blockquote>")
            index += 1
            continue
        if (
            "|" in stripped
            and index + 1 < len(lines)
            and _is_table_separator(lines[index + 1])
        ):
            close_list()
            header = _split_table_row(stripped)
            index += 2
            rows: list[list[str]] = []
            while index < len(lines) and lines[index].strip() and "|" in lines[index]:
                rows.append(_split_table_row(lines[index]))
                index += 1
            out.append(_render_table(header, rows))
            continue
        item = re.match(r"^\s*[-*]\s+(.*)$", stripped)
        if item:
            if list_tag != "ul":
                close_list()
                out.append("<ul>")
                list_tag = "ul"
            out.append(f"<li>{_md_inline(item.group(1))}</li>")
            index += 1
            continue
        item = re.match(r"^\s*\d+[.)]\s+(.*)$", stripped)
        if item:
            if list_tag != "ol":
                close_list()
                out.append("<ol>")
                list_tag = "ol"
            out.append(f"<li>{_md_inline(item.group(1))}</li>")
            index += 1
            continue
        close_list()
        out.append(f"<p>{_md_inline(stripped)}</p>")
        index += 1
    close_list()
    if in_code and code:
        out.append(f"<pre><code>{escape(chr(10).join(code))}</code></pre>")
    return chr(10).join(out)


DOC_STYLE = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; padding: 36px 40px 64px; background: #ffffff; color: #18181b;
  font: 15px/1.75 ui-sans-serif, system-ui, -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; }
article { max-width: 880px; margin: 0 auto; }
h1 { font-size: 24px; line-height: 1.3; margin: 0 0 6px; letter-spacing: -0.01em; }
h2 { font-size: 16px; margin: 28px 0 10px; padding-bottom: 6px; border-bottom: 1px solid rgba(0,0,0,0.08); }
h3 { font-size: 14px; margin: 20px 0 8px; }
p { margin: 8px 0; }
blockquote { margin: 0 0 18px; padding: 8px 14px; border-left: 3px solid #d4d4d8;
  color: #52525b; background: rgba(0,0,0,0.03); border-radius: 0 6px 6px 0; }
ul, ol { margin: 8px 0; padding-left: 22px; }
li { margin: 4px 0; }
html { scroll-behavior: smooth; }
/* 右侧目录大纲：与文档编辑器一致，默认收起成右侧轨道，悬停显示列表，点 ‹ 展开卡片 */
.wiki-outline { position: fixed; right: 0; top: 50%; transform: translateY(-50%); z-index: 20; }
.wiki-outline-rail { position: relative; display: flex; flex-direction: column; align-items: center;
  gap: 7px; width: 18px; padding: 6px 0; background: rgba(255,255,255,0.92);
  border: 1px solid rgba(0,0,0,0.08); border-right: 0; border-radius: 10px 0 0 10px; }
.wiki-outline-expand, .wiki-outline-arrow { display: inline-flex; align-items: center; justify-content: center;
  padding: 0; font-size: 15px; line-height: 1; color: rgba(29,29,31,0.42); background: transparent;
  border: 0; border-radius: 8px; cursor: pointer; transition: opacity .15s, color .15s, background-color .15s; }
.wiki-outline-expand { width: 16px; height: 22px; font-size: 13px; color: rgba(29,29,31,0.32); border-radius: 6px; }
.wiki-outline-expand:hover, .wiki-outline-arrow:hover { color: #18181b; background: rgba(0,0,0,0.06); }
.wiki-outline-dash { width: 8px; height: 2px; padding: 0; background: rgba(29,29,31,0.28);
  border: 0; border-radius: 2px; cursor: pointer; transition: width .15s, background-color .15s; }
.wiki-outline-dash.is-h2 { width: 8px; }
.wiki-outline-dash.is-h3 { width: 6px; }
.wiki-outline-dash:hover { width: 12px; background: #18181b; }
.wiki-outline-flyout { position: absolute; right: calc(100% + 8px); top: 50%; width: 240px;
  max-height: 60vh; padding: 8px; overflow: auto; background: #fff; border: 1px solid rgba(0,0,0,0.08);
  border-radius: 10px; box-shadow: 0 12px 32px rgba(15,23,42,0.16); transform: translateY(-50%); }
.wiki-outline-head { padding: 2px 8px 6px; font-size: 12px; color: rgba(29,29,31,0.4); }
.wiki-outline-card { position: relative; width: 244px; max-height: 60vh; overflow: auto;
  background: #fff; border: 1px solid rgba(0,0,0,0.06); border-radius: 16px;
  box-shadow: 0 10px 30px rgba(15,23,42,0.08); }
.wiki-outline-card-head { position: sticky; top: 0; z-index: 1; display: flex; align-items: center;
  justify-content: space-between; padding: 10px 10px 10px 14px; font-size: 12.5px;
  color: rgba(29,29,31,0.45); background: #fff; border-bottom: 1px solid rgba(0,0,0,0.06); }
.wiki-outline-arrow { width: 24px; height: 24px; }
.wiki-outline-list { padding: 6px 0 8px; }
.wiki-outline-item { display: block; width: calc(100% - 12px); margin: 1px 6px; padding: 6px 10px;
  overflow: hidden; font: inherit; font-size: 13px; line-height: 1.4; color: inherit; text-align: left;
  text-overflow: ellipsis; white-space: nowrap; background: transparent; border: 0; border-radius: 8px; cursor: pointer; }
.wiki-outline-flyout .wiki-outline-item { width: 100%; margin: 0; padding: 5px 8px; font-size: 12.5px;
  border-radius: 6px; }
.wiki-outline-item.is-h3 { padding-left: 26px; color: #6e6e73; }
.wiki-outline-item:hover { color: #18181b; background: rgba(0,0,0,0.05); }
code { font-family: ui-monospace, "JetBrains Mono", Consolas, monospace; font-size: 13px;
  background: rgba(0,0,0,0.05); padding: 1px 5px; border-radius: 4px; }
pre { background: rgba(0,0,0,0.05); padding: 12px 14px; border-radius: 8px; overflow: auto; }
pre code { background: none; padding: 0; }
.table-wrap { margin: 10px 0 16px; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 13px; line-height: 1.55; }
th, td { border: 1px solid rgba(0,0,0,0.09); padding: 6px 10px; text-align: left; vertical-align: top; }
th { background: rgba(0,0,0,0.035); font-weight: 600; white-space: nowrap; }
tbody tr:nth-child(even) td { background: rgba(0,0,0,0.015); }
a { color: #18181b; text-decoration: underline; text-underline-offset: 2px; }
@media (prefers-color-scheme: dark) {
  body { background: #0b0b0b; color: #ededed; }
  h2 { border-bottom-color: rgba(255,255,255,0.12); }
  blockquote { border-left-color: #3f3f46; color: #a1a1a1; background: rgba(255,255,255,0.04); }
  code, pre { background: rgba(255,255,255,0.07); }
  th { background: rgba(255,255,255,0.06); }
  th, td { border-color: rgba(255,255,255,0.12); }
  tbody tr:nth-child(even) td { background: rgba(255,255,255,0.025); }
  .wiki-outline-rail { background: rgba(44,44,46,0.92); border-color: rgba(255,255,255,0.12); }
  .wiki-outline-expand, .wiki-outline-arrow { color: rgba(245,245,247,0.5); }
  .wiki-outline-expand:hover, .wiki-outline-arrow:hover { color: #ededed; background: rgba(255,255,255,0.1); }
  .wiki-outline-dash { background: rgba(245,245,247,0.3); }
  .wiki-outline-dash:hover { background: #ededed; }
  .wiki-outline-flyout, .wiki-outline-card { background: #111; border-color: rgba(255,255,255,0.12);
    box-shadow: 0 12px 32px rgba(0,0,0,0.5); }
  .wiki-outline-head, .wiki-outline-card-head { color: rgba(245,245,247,0.4); background: #111;
    border-bottom-color: rgba(255,255,255,0.1); }
  .wiki-outline-item { color: #ededed; }
  .wiki-outline-item.is-h3 { color: #a1a1a1; }
  .wiki-outline-item:hover { color: #ededed; background: rgba(255,255,255,0.08); }
  a { color: #ededed; }
}
"""


DOC_HEIGHT_SCRIPT = (
    "<script>(function(){"
    "function send(){"
    "window.parent.postMessage({type:'wiki-doc-height',"
    "height:Math.ceil(document.documentElement.scrollHeight)},'*');}"
    "window.addEventListener('load',send);"
    "if(window.ResizeObserver){new ResizeObserver(send).observe(document.body);}"
    "setTimeout(send,100);})();</script>"
)


OUTLINE_HEADING = re.compile(r'<h([23]) id="(sec-\d+)">(.*?)</h\1>', re.S)


def _outline_html(body: str) -> str:
    """与文档编辑器一致的右侧大纲：默认收起为轨道，悬停显示飞层，‹ 展开卡片。"""
    items: list[tuple[int, str, str, str]] = []
    for match in OUTLINE_HEADING.finditer(body):
        level, anchor, label = int(match.group(1)), match.group(2), match.group(3)
        plain = unescape(re.sub(r"<[^>]+>", "", label)).strip()
        items.append((level, anchor, label, plain))
    if not items:
        return ""

    def buttons() -> str:
        return "".join(
            f'<button type="button" class="wiki-outline-item is-h{level}" data-target="{anchor}"'
            f' title="{escape(plain, quote=True)}">{label}</button>'
            for level, anchor, label, plain in items
        )

    dashes = "".join(
        f'<button type="button" class="wiki-outline-dash is-h{level}" data-target="{anchor}"'
        f' title="{escape(plain, quote=True)}" aria-label="{escape(plain, quote=True)}"></button>'
        for level, anchor, _label, plain in items[:14]
    )
    return (
        '<div class="wiki-outline" id="wikiOutline">'
        '<aside class="wiki-outline-card" hidden>'
        '<div class="wiki-outline-card-head"><span>大纲</span>'
        '<button type="button" class="wiki-outline-arrow" data-outline-collapse'
        ' aria-label="折叠大纲" title="折叠大纲">›</button></div>'
        f'<div class="wiki-outline-list">{buttons()}</div></aside>'
        '<div class="wiki-outline-rail">'
        '<button type="button" class="wiki-outline-expand" data-outline-expand'
        ' aria-label="展开大纲" title="展开大纲">‹</button>'
        f'{dashes}'
        '<div class="wiki-outline-flyout" hidden><div class="wiki-outline-head">大纲</div>'
        f'<div class="wiki-outline-list">{buttons()}</div></div>'
        "</div></div>"
    )


OUTLINE_SCRIPT = (
    "<script>(function(){"
    "var root=document.getElementById('wikiOutline');if(!root)return;"
    "var rail=root.querySelector('.wiki-outline-rail');"
    "var card=root.querySelector('.wiki-outline-card');"
    "var flyout=root.querySelector('.wiki-outline-flyout');"
    "var expand=root.querySelector('[data-outline-expand]');"
    "var collapse=root.querySelector('[data-outline-collapse]');"
    "var timer=null;"
    "function setExpanded(open){card.hidden=!open;rail.hidden=open;if(open){flyout.hidden=true;}}"
    "function showFlyout(){if(timer){clearTimeout(timer);timer=null;}if(!rail.hidden){flyout.hidden=false;}}"
    "function hideFlyout(){if(timer)clearTimeout(timer);timer=setTimeout(function(){flyout.hidden=true;timer=null;},160);}"
    "function jump(anchor){if(!anchor)return;var target=document.getElementById(anchor);if(!target)return;"
    "target.scrollIntoView({behavior:'smooth',block:'start'});}"
    "if(expand){expand.addEventListener('click',function(e){e.preventDefault();e.stopPropagation();setExpanded(true);});}"
    "if(collapse){collapse.addEventListener('click',function(e){e.preventDefault();e.stopPropagation();setExpanded(false);});}"
    "if(rail){rail.addEventListener('mouseenter',showFlyout);rail.addEventListener('mouseleave',hideFlyout);}"
    "root.addEventListener('click',function(e){var btn=e.target.closest('[data-target]');if(!btn)return;"
    "e.preventDefault();e.stopPropagation();jump(btn.getAttribute('data-target'));flyout.hidden=true;});"
    "setExpanded(false);"
    "})();</script>"
)


def doc_html(title: str, markdown: str) -> str:
    body = markdown_to_html(markdown, toc=True)
    outline = _outline_html(body)
    return (
        "<!--wiki-doc-->"
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title><style>{DOC_STYLE}</style></head>"
        f"<body><article>{body}</article>{outline}{OUTLINE_SCRIPT if outline else ''}"
        f"{DOC_HEIGHT_SCRIPT}</body></html>"
    )
