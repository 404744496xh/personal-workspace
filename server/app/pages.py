"""独立部署时的页面入口：登录页与工作台外壳。

前端 bundle 完全沿用 Halo 插件那份构建产物，只是改由本服务托管，
所以这里只负责注入用户名和静态资源引用。
"""

import secrets
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.api.deps import COOKIE_NAME

router = APIRouter()

ASSET_PREFIX = "/plugins/personal-workspace/assets"


def ui_dist_dir() -> Path:
    # server/app/pages.py -> 仓库根/plugin/ui/build/dist
    return Path(__file__).resolve().parents[2] / "plugin" / "ui" / "build" / "dist"


def _is_authorized(request: Request) -> bool:
    token = request.app.state.settings.workspace_token
    if not token:
        return True
    cookie = request.cookies.get(COOKIE_NAME, "")
    return secrets.compare_digest(cookie, token)


def _login_page(next_path: str, error: str = "") -> str:
    error_html = f'<p class="error">{error}</p>' if error else ""
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>登录 · 个人工作台</title>
  <style>
    :root {{ color-scheme: light dark; }}
    body {{ margin: 0; min-height: 100vh; display: grid; place-items: center;
      font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
      background: #f5f5f4; color: #1c1917; }}
    main {{ width: min(360px, 90vw); padding: 32px; border-radius: 16px;
      background: #fff; box-shadow: 0 8px 30px rgb(0 0 0 / 8%); }}
    h1 {{ margin: 0 0 8px; font-size: 20px; }}
    p {{ margin: 0 0 20px; color: #78716c; font-size: 14px; }}
    input {{ width: 100%; box-sizing: border-box; padding: 10px 12px; font-size: 15px;
      border: 1px solid #d6d3d1; border-radius: 10px; background: transparent; color: inherit; }}
    button {{ margin-top: 16px; width: 100%; padding: 10px 12px; font-size: 15px;
      border: 0; border-radius: 10px; background: #2563eb; color: #fff; cursor: pointer; }}
    .error {{ color: #dc2626; }}
    @media (prefers-color-scheme: dark) {{
      body {{ background: #0b0b0c; color: #f5f5f4; }}
      main {{ background: #151517; }}
      input {{ border-color: #333; }}
    }}
  </style>
</head>
<body>
  <main>
    <h1>个人工作台</h1>
    <p>输入访问令牌继续</p>
    {error_html}
    <form method="post" action="/login">
      <input type="password" name="token" autofocus autocomplete="current-password" placeholder="访问令牌" />
      <input type="hidden" name="next" value="{next_path}" />
      <button type="submit">进入</button>
    </form>
  </main>
</body>
</html>"""


def _workspace_page(username: str, shortcuts: dict[str, str]) -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>个人工作台</title>
  <link rel="stylesheet" href="{ASSET_PREFIX}/workspace.css" />
</head>
<body>
  <div id="workspace-app"
       data-username="{username}"
       data-collapse-shortcut="{shortcuts['collapse']}"
       data-quick-todo-shortcut="{shortcuts['quick_todo']}"
       data-search-shortcut="{shortcuts['search']}"></div>
  <script type="module" src="{ASSET_PREFIX}/workspace.js"></script>
</body>
</html>"""


@router.get("/", include_in_schema=False)
async def index() -> RedirectResponse:
    return RedirectResponse("/workspace", status_code=302)


@router.get("/workspace", response_class=HTMLResponse, include_in_schema=False)
async def workspace(request: Request) -> HTMLResponse:
    if not _is_authorized(request):
        return HTMLResponse(_login_page("/workspace"), status_code=200)
    username = request.app.state.settings.workspace_owner
    shortcuts = await _shortcuts(request, username)
    return HTMLResponse(_workspace_page(username, shortcuts))


async def _shortcuts(request: Request, owner: str) -> dict[str, str]:
    """快捷键存在用户设置里，页面渲染时注入到 dataset。"""
    from app.services import settings as settings_service

    async with request.app.state.db.sessionmaker() as session:
        view = await settings_service.get_settings(session, owner)
    return {
        "collapse": view.collapse_shortcut,
        "quick_todo": view.quick_todo_shortcut,
        "search": view.search_shortcut,
    }


@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_form(next: str = "/workspace") -> HTMLResponse:
    return HTMLResponse(_login_page(next))


@router.post("/login", include_in_schema=False)
async def login(request: Request, token: str = Form(""), next: str = Form("/workspace")):
    expected = request.app.state.settings.workspace_token
    if expected and not secrets.compare_digest(token.strip(), expected):
        return HTMLResponse(_login_page(next, "令牌不正确"), status_code=401)
    # 只允许站内跳转，避免开放重定向
    target = next if next.startswith("/") and not next.startswith("//") else "/workspace"
    response = RedirectResponse(target, status_code=303)
    if expected:
        response.set_cookie(
            COOKIE_NAME,
            expected,
            max_age=30 * 24 * 3600,
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
        )
    return response


@router.get("/logout", include_in_schema=False)
async def logout() -> RedirectResponse:
    response = RedirectResponse("/login", status_code=302)
    response.delete_cookie(COOKIE_NAME)
    return response
