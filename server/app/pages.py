"""页面入口：登录、注册与工作台外壳。

前端 bundle 完全沿用 Halo 插件那份构建产物，这里只负责注入当前用户和静态资源。
"""

from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.api.deps import SESSION_COOKIE
from app.api.errors import ApiError
from app.services import auth as auth_service

router = APIRouter()

ASSET_PREFIX = "/plugins/personal-workspace/assets"
SESSION_MAX_AGE = 30 * 24 * 3600


def ui_dist_dir() -> Path:
    # server/app/pages.py -> 仓库根/plugin/ui/build/dist
    return Path(__file__).resolve().parents[2] / "plugin" / "ui" / "build" / "dist"


_AUTH_CSS = """
    :root {
      color-scheme: light dark;
      --bg: #f6f6f4;
      --glow-1: rgb(59 130 246 / 0.20);
      --glow-2: rgb(168 85 247 / 0.16);
      --card: rgb(255 255 255 / 0.82);
      --card-border: rgb(0 0 0 / 0.07);
      --text: #17171a;
      --muted: #6f6f78;
      --field: rgb(255 255 255 / 0.75);
      --field-border: rgb(0 0 0 / 0.10);
      --ring: rgb(37 99 235 / 0.22);
      --accent: #2563eb;
      --accent-2: #7c3aed;
      --danger: #dc2626;
      --shadow: 0 24px 60px -20px rgb(23 23 26 / 0.25);
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --bg: #09090b;
        --glow-1: rgb(59 130 246 / 0.22);
        --glow-2: rgb(168 85 247 / 0.18);
        --card: rgb(20 20 23 / 0.78);
        --card-border: rgb(255 255 255 / 0.08);
        --text: #f4f4f5;
        --muted: #a1a1aa;
        --field: rgb(255 255 255 / 0.04);
        --field-border: rgb(255 255 255 / 0.12);
        --ring: rgb(96 165 250 / 0.28);
        --accent: #3b82f6;
        --accent-2: #8b5cf6;
        --danger: #f87171;
        --shadow: 0 30px 70px -24px rgb(0 0 0 / 0.8);
      }
    }
    * { box-sizing: border-box; }
    html, body { height: 100%; }
    body {
      margin: 0; display: grid; place-items: center; padding: 24px;
      background: var(--bg); color: var(--text);
      font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", "PingFang SC",
        "Microsoft YaHei", sans-serif;
      -webkit-font-smoothing: antialiased; overflow: hidden;
    }
    body::before, body::after {
      content: ""; position: fixed; border-radius: 999px;
      filter: blur(10px); pointer-events: none;
    }
    body::before {
      width: 520px; height: 520px; left: -140px; top: -160px;
      background: radial-gradient(circle, var(--glow-1), transparent 68%);
    }
    body::after {
      width: 560px; height: 560px; right: -180px; bottom: -200px;
      background: radial-gradient(circle, var(--glow-2), transparent 68%);
    }
    .grid {
      position: fixed; inset: 0; pointer-events: none;
      background-image:
        linear-gradient(to right, rgb(0 0 0 / 0.035) 1px, transparent 1px),
        linear-gradient(to bottom, rgb(0 0 0 / 0.035) 1px, transparent 1px);
      background-size: 56px 56px;
      mask-image: radial-gradient(circle at 50% 45%, black, transparent 72%);
    }
    @media (prefers-color-scheme: dark) {
      .grid {
        background-image:
          linear-gradient(to right, rgb(255 255 255 / 0.04) 1px, transparent 1px),
          linear-gradient(to bottom, rgb(255 255 255 / 0.04) 1px, transparent 1px);
      }
    }
    main {
      position: relative; width: min(392px, 100%); padding: 36px 32px 30px;
      border-radius: 24px; background: var(--card); border: 1px solid var(--card-border);
      box-shadow: var(--shadow); backdrop-filter: blur(18px) saturate(1.2);
      animation: rise 0.5s cubic-bezier(0.22, 1, 0.36, 1) both;
    }
    @keyframes rise {
      from { opacity: 0; transform: translateY(14px) scale(0.99); }
      to { opacity: 1; transform: none; }
    }
    @media (prefers-reduced-motion: reduce) { main { animation: none; } }
    .brand { display: flex; align-items: center; gap: 12px; margin-bottom: 26px; }
    .mark {
      width: 44px; height: 44px; border-radius: 13px; flex: none;
      display: grid; place-items: center;
      background: linear-gradient(140deg, var(--accent), var(--accent-2));
      box-shadow: 0 10px 24px -8px rgb(37 99 235 / 0.55);
    }
    .mark svg { width: 22px; height: 22px; fill: #fff; }
    .brand-text { line-height: 1.2; }
    .brand-text strong { display: block; font-size: 15px; letter-spacing: 0.01em; }
    .brand-text span {
      font-size: 11px; letter-spacing: 0.18em; text-transform: uppercase; color: var(--muted);
    }
    h1 { margin: 0 0 8px; font-size: 24px; letter-spacing: -0.02em; }
    .sub { margin: 0 0 24px; font-size: 14px; line-height: 1.6; color: var(--muted); }
    label { display: block; font-size: 13px; font-weight: 600; margin: 0 0 8px; }
    .field { position: relative; margin-bottom: 16px; }
    .field input {
      width: 100%; height: 46px; padding: 0 46px 0 14px; font-size: 15px;
      color: var(--text); background: var(--field); border: 1px solid var(--field-border);
      border-radius: 12px; outline: none;
      transition: border-color 0.15s, box-shadow 0.15s, background 0.15s;
    }
    .field.plain input { padding-right: 14px; }
    .field input::placeholder { color: var(--muted); opacity: 0.75; }
    .field input:focus {
      border-color: var(--accent); box-shadow: 0 0 0 4px var(--ring); background: transparent;
    }
    .toggle {
      position: absolute; right: 6px; top: 6px; width: 34px; height: 34px;
      display: grid; place-items: center; border: 0; border-radius: 9px;
      background: transparent; color: var(--muted); cursor: pointer;
    }
    .toggle:hover { background: rgb(127 127 127 / 0.12); color: var(--text); }
    .toggle svg { width: 18px; height: 18px; fill: currentColor; }
    button.submit {
      margin-top: 6px; width: 100%; height: 46px;
      display: inline-flex; align-items: center; justify-content: center; gap: 8px;
      border: 0; border-radius: 12px; font-size: 15px; font-weight: 600; color: #fff;
      background: linear-gradient(120deg, var(--accent), var(--accent-2));
      box-shadow: 0 14px 30px -14px rgb(37 99 235 / 0.65);
      cursor: pointer; transition: transform 0.15s, box-shadow 0.15s, filter 0.15s;
    }
    button.submit:hover { transform: translateY(-1px); filter: brightness(1.05); }
    button.submit:active { transform: translateY(0); }
    button.submit:focus-visible { outline: none; box-shadow: 0 0 0 4px var(--ring); }
    button.submit svg { width: 17px; height: 17px; fill: currentColor; }
    .error {
      display: flex; align-items: center; gap: 8px; margin: 0 0 18px; padding: 10px 12px;
      font-size: 13px; color: var(--danger); background: rgb(220 38 38 / 0.08);
      border: 1px solid rgb(220 38 38 / 0.18); border-radius: 10px;
    }
    .error svg { width: 16px; height: 16px; flex: none; fill: currentColor; }
    .switch { margin: 18px 0 0; font-size: 13px; color: var(--muted); text-align: center; }
    .switch a { color: var(--accent); text-decoration: none; font-weight: 600; }
    .switch a:hover { text-decoration: underline; }
    footer {
      margin-top: 24px; padding-top: 18px; border-top: 1px solid var(--card-border);
      display: flex; align-items: center; gap: 7px; font-size: 12px; color: var(--muted);
    }
    footer .dot {
      width: 6px; height: 6px; border-radius: 50%;
      background: #22c55e; box-shadow: 0 0 0 3px rgb(34 197 94 / 0.18);
    }
    @media (max-width: 420px) {
      main { padding: 28px 22px 24px; border-radius: 20px; }
      h1 { font-size: 21px; }
    }
"""

_MARK = (
    '<div class="mark" aria-hidden="true">'
    '<svg viewBox="0 0 24 24"><path d="M4 4h6v6H4V4zm10 0h6v6h-6V4zM4 14h6v6H4v-6zm10 0h6v6h-6v-6z"/></svg>'
    "</div>"
)

_EYE_ICON = (
    '<svg viewBox="0 0 24 24"><path d="M12 5c-5 0-9 4.5-10 7 1 2.5 5 7 10 7s9-4.5 10-7'
    'c-1-2.5-5-7-10-7Zm0 11.5a4.5 4.5 0 1 1 0-9 4.5 4.5 0 0 1 0 9Zm0-2.2a2.3 2.3 0 1 0 0-4.6 '
    '2.3 2.3 0 0 0 0 4.6Z"/></svg>'
)

_ARROW_ICON = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13.2 5.3a1 1 0 0 1 1.4 0l6 6a1 1 0 0 1 0 '
    '1.4l-6 6a1 1 0 0 1-1.4-1.4L17.6 13H4a1 1 0 1 1 0-2h13.6l-4.4-4.3a1 1 0 0 1 0-1.4Z"/></svg>'
)

_ERROR_ICON = (
    '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2.5a7.5 7.5 0 1 1 0 15 7.5 7.5 0 0 '
    '1 0-15Zm0 3.8a1 1 0 0 0-1 1v3.2a1 1 0 1 0 2 0V7.3a1 1 0 0 0-1-1Zm0 7.6a1.1 1.1 0 1 0 '
    '0 2.2 1.1 1.1 0 0 0 0-2.2Z"/></svg>'
)

_PASSWORD_SCRIPT = """
    const input = document.getElementById('password');
    const toggle = document.getElementById('toggle');
    toggle.addEventListener('click', () => {
      const visible = input.type === 'text';
      input.type = visible ? 'password' : 'text';
      toggle.setAttribute('aria-label', visible ? '显示密码' : '隐藏密码');
      input.focus();
    });
"""


def _error_block(error: str) -> str:
    if not error:
        return ""
    return f'<p class="error" role="alert">{_ERROR_ICON}{error}</p>'


def _login_page(next_path: str, error: str = "", username: str = "") -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>登录 · 个人工作台</title>
  <style>{_AUTH_CSS}</style>
</head>
<body>
  <div class="grid"></div>
  <main>
    <div class="brand">
      {_MARK}
      <div class="brand-text"><strong>个人工作台</strong><span>Workspace</span></div>
    </div>
    <h1>欢迎回来</h1>
    <p class="sub">登录后继续管理你的待办、项目与文档。</p>
    {_error_block(error)}
    <form method="post" action="/login">
      <label for="username">用户名</label>
      <div class="field plain">
        <input id="username" name="username" value="{username}" required
               autocomplete="username" placeholder="输入用户名" />
      </div>
      <label for="password">密码</label>
      <div class="field">
        <input id="password" type="password" name="password" required
               autocomplete="current-password" placeholder="输入密码" />
        <button class="toggle" type="button" id="toggle" aria-label="显示密码">{_EYE_ICON}</button>
      </div>
      <input type="hidden" name="next" value="{next_path}" />
      <button class="submit" type="submit">登录{_ARROW_ICON}</button>
    </form>
    <p class="switch">还没有账号？<a href="/register">注册一个</a></p>
    <footer><span class="dot"></span>数据保存在你自己的服务器</footer>
  </main>
  <script>{_PASSWORD_SCRIPT}</script>
</body>
</html>"""


def _register_page(error: str = "", username: str = "", display_name: str = "") -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>注册 · 个人工作台</title>
  <style>{_AUTH_CSS}</style>
</head>
<body>
  <div class="grid"></div>
  <main>
    <div class="brand">
      {_MARK}
      <div class="brand-text"><strong>个人工作台</strong><span>Workspace</span></div>
    </div>
    <h1>创建账号</h1>
    <p class="sub">注册后即可开始使用，数据只属于你自己。</p>
    {_error_block(error)}
    <form method="post" action="/register">
      <label for="username">用户名</label>
      <div class="field plain">
        <input id="username" name="username" value="{username}" required minlength="3"
               maxlength="32" pattern="[a-z0-9][a-z0-9_-]{{2,31}}" autocomplete="username"
               placeholder="3-32 位小写字母、数字、_ 或 -" />
      </div>
      <label for="display_name">显示名称（可选）</label>
      <div class="field plain">
        <input id="display_name" name="display_name" value="{display_name}" maxlength="64"
               autocomplete="nickname" placeholder="用于页面右上角显示" />
      </div>
      <label for="password">密码</label>
      <div class="field">
        <input id="password" type="password" name="password" required minlength="10"
               autocomplete="new-password" placeholder="至少 10 位，含字母和数字" />
        <button class="toggle" type="button" id="toggle" aria-label="显示密码">{_EYE_ICON}</button>
      </div>
      <button class="submit" type="submit">注册并进入{_ARROW_ICON}</button>
    </form>
    <p class="switch">已有账号？<a href="/login">直接登录</a></p>
    <footer><span class="dot"></span>数据保存在你自己的服务器</footer>
  </main>
  <script>{_PASSWORD_SCRIPT}</script>
</body>
</html>"""


def _workspace_page(username: str, display_name: str, shortcuts: dict[str, str]) -> str:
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
       data-username="{display_name or username}"
       data-collapse-shortcut="{shortcuts['collapse']}"
       data-quick-todo-shortcut="{shortcuts['quick_todo']}"
       data-search-shortcut="{shortcuts['search']}"></div>
  <script type="module" src="{ASSET_PREFIX}/workspace.js"></script>
</body>
</html>"""


async def _resolve_user(request: Request):
    """按 Cookie 解析当前登录用户；兼容旧的单令牌 Cookie。"""
    raw = request.cookies.get(SESSION_COOKIE) or request.cookies.get("workspace_token")
    if not raw:
        return None
    async with request.app.state.db.sessionmaker() as session:
        return await auth_service.resolve_session(session, raw)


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


def _set_session_cookie(response: Response, request: Request, raw: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        raw,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


@router.get("/", include_in_schema=False)
async def index() -> RedirectResponse:
    return RedirectResponse("/workspace", status_code=302)


@router.get("/workspace", response_class=HTMLResponse, include_in_schema=False)
async def workspace(request: Request) -> HTMLResponse:
    user = await _resolve_user(request)
    if user is None:
        return RedirectResponse("/login?next=/workspace", status_code=302)
    shortcuts = await _shortcuts(request, user.username)
    return HTMLResponse(_workspace_page(user.username, user.display_name, shortcuts))


@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_form(request: Request, next: str = "/workspace") -> HTMLResponse:
    user = await _resolve_user(request)
    if user is not None:
        return RedirectResponse("/workspace", status_code=302)
    return HTMLResponse(_login_page(next))


@router.post("/login", include_in_schema=False)
async def login(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    next: str = Form("/workspace"),
):
    target = next if next.startswith("/") and not next.startswith("//") else "/workspace"
    try:
        async with request.app.state.db.sessionmaker() as session:
            _, raw = await auth_service.authenticate(
                session,
                username,
                password,
                ip=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
            )
    except ApiError as error:
        return HTMLResponse(
            _login_page(target, error.message, username), status_code=error.status_code
        )
    response = RedirectResponse(target, status_code=303)
    _set_session_cookie(response, request, raw)
    return response


@router.get("/register", response_class=HTMLResponse, include_in_schema=False)
async def register_form() -> HTMLResponse:
    return HTMLResponse(_register_page())


@router.post("/register", include_in_schema=False)
async def register(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    display_name: str = Form(""),
):
    if not request.app.state.settings.registration_enabled:
        return HTMLResponse(
            _register_page("注册已关闭", username, display_name), status_code=403
        )
    try:
        async with request.app.state.db.sessionmaker() as session:
            await auth_service.register(session, username, password, display_name)
            _, raw = await auth_service.authenticate(
                session,
                username,
                password,
                ip=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
            )
    except ApiError as error:
        return HTMLResponse(
            _register_page(error.message, username, display_name),
            status_code=error.status_code,
        )
    response = RedirectResponse("/workspace", status_code=303)
    _set_session_cookie(response, request, raw)
    return response


@router.get("/logout", include_in_schema=False)
async def logout(request: Request) -> RedirectResponse:
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        async with request.app.state.db.sessionmaker() as session:
            await auth_service.logout(session, raw)
    response = RedirectResponse("/login", status_code=302)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie("workspace_token", path="/")
    return response
