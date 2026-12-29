"""管理后台页面入口。

布局参考主流后台（shadcn/Tabler/Vercel）：固定侧栏 + 顶栏 + 卡片；
用户操作走行尾菜单和弹窗，日志用右侧抽屉看详情，调试台左右分栏。
原生 HTML/CSS/JS 放在同模块 `static/`，不引入构建。
"""

from html import escape
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.pages import resolve_user

router = APIRouter()

_STATIC = Path(__file__).resolve().parent / "static"


def _asset(name: str) -> str:
    return (_STATIC / name).read_text(encoding="utf-8")


_CSS = _asset("admin.css")
_HTML = _asset("admin.html")
_SCRIPT = _asset("admin.js")


def _page(username: str, display_name: str) -> str:
    initial = (display_name or username or "?")[:1].upper()
    return (
        _HTML.replace("__CSS__", _CSS)
        .replace("__SCRIPT__", _SCRIPT)
        .replace("__USERNAME__", escape(display_name or username))
        .replace("__INITIAL__", escape(initial))
    )


@router.get("/admin", response_class=HTMLResponse, include_in_schema=False)
async def admin(request: Request, user=Depends(resolve_user)):
    if user is None:
        return RedirectResponse("/login?next=/admin", status_code=302)
    if user.role != "admin":
        return HTMLResponse(
            "<h1>403</h1><p>需要管理员权限。</p><p><a href='/workspace'>返回工作台</a></p>",
            status_code=403,
        )
    return HTMLResponse(_page(user.username, user.display_name))
