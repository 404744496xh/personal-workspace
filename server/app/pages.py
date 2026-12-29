"""页面入口：登录、注册与工作台外壳。

前端 bundle 由 Vite 构建并放在固定的 dist 目录，这里只负责注入当前用户和静态资源。
"""

import secrets
from dataclasses import dataclass
from html import escape
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.core import server_settings
from app.core.deps import LEGACY_COOKIE, SESSION_COOKIE
from app.core.errors import ApiError
from app.modules.auth import service as auth_service

router = APIRouter()

ASSET_PREFIX = "/plugins/personal-workspace/assets"
SESSION_MAX_AGE = 30 * 24 * 3600


def ui_dist_dir() -> Path:
    # server/app/pages.py -> 仓库根/web/build/dist
    return Path(__file__).resolve().parents[2] / "web" / "build" / "dist"


_AUTH_CSS = """
    :root {
      color-scheme: light;
      --bg: light-dark(#fafafa, #0a0a0a);
      --glow-1: light-dark(rgb(0 0 0 / 0.04), rgb(255 255 255 / 0.05));
      --glow-2: light-dark(rgb(0 0 0 / 0.03), rgb(255 255 255 / 0.035));
      --card: light-dark(rgb(255 255 255 / 0.92), rgb(17 17 17 / 0.92));
      --card-border: light-dark(#e4e4e7, #262626);
      --text: light-dark(#18181b, #ededed);
      --muted: light-dark(#52525b, #a1a1a1);
      --field: light-dark(#ffffff, #141414);
      --field-border: light-dark(#e4e4e7, #2a2a2a);
      --ring: light-dark(rgb(0 0 0 / 0.07), rgb(255 255 255 / 0.10));
      --btn: light-dark(#18181b, #ededed);
      --btn-fg: light-dark(#ffffff, #0a0a0a);
      --danger: light-dark(#dc2626, #f87171);
      --grid-line: light-dark(rgb(0 0 0 / 0.035), rgb(255 255 255 / 0.04));
      --shadow-color: light-dark(rgb(0 0 0 / 0.08), rgb(0 0 0 / 0.6));
      --shadow: 0 24px 60px -24px var(--shadow-color);
    }
    :root[data-theme="light"] { color-scheme: light; }
    :root[data-theme="dark"] { color-scheme: dark; }
    @media (prefers-color-scheme: dark) {
      :root:not([data-theme="light"]) { color-scheme: dark; }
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
        linear-gradient(to right, var(--grid-line) 1px, transparent 1px),
        linear-gradient(to bottom, var(--grid-line) 1px, transparent 1px);
      background-size: 56px 56px;
      mask-image: radial-gradient(circle at 50% 45%, black, transparent 72%);
    }
    .theme-toggle { position: fixed; top: 16px; right: 16px; z-index: 5; width: 36px; height: 36px;
      display: grid; place-items: center; border: 1px solid var(--card-border); border-radius: 10px;
      background: var(--card); color: var(--muted); cursor: pointer; backdrop-filter: blur(10px); }
    .theme-toggle:hover { color: var(--text); }
    .theme-toggle svg { width: 17px; height: 17px; stroke: currentColor; fill: none; stroke-width: 1.6; }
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
      background: var(--btn);
    }
    .mark svg { width: 22px; height: 22px; fill: var(--btn-fg); }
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
      border-color: var(--field-border); box-shadow: 0 0 0 4px var(--ring); background: var(--field);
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
      border: 0; border-radius: 12px; font-size: 15px; font-weight: 600;
      color: var(--btn-fg); background: var(--btn);
      cursor: pointer; transition: transform 0.15s, opacity 0.15s;
    }
    button.submit:hover { opacity: 0.9; }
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
    .switch a { color: var(--text); text-decoration: underline; text-underline-offset: 2px; }
    .switch a:hover { opacity: 0.8; }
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

    const SUN_ICON = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4"/></svg>';
    const MOON_ICON = '<svg viewBox="0 0 24 24"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/></svg>';
    function preferredTheme() {
      const explicit = document.documentElement.dataset.theme;
      if (explicit) return explicit;
      return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    }
    function updateThemeIcon() {
      const button = document.getElementById('theme-toggle');
      if (!button) return;
      const dark = preferredTheme() === 'dark';
      button.innerHTML = dark ? SUN_ICON : MOON_ICON;
      button.title = dark ? '切换到浅色模式' : '切换到深色模式';
    }
    function toggleTheme() {
      const next = preferredTheme() === 'dark' ? 'light' : 'dark';
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem('ws-theme', next); } catch {}
      updateThemeIcon();
    }
    updateThemeIcon();
    document.getElementById('theme-toggle').addEventListener('click', toggleTheme);
"""


def _error_block(error: str) -> str:
    if not error:
        return ""
    return f'<p class="error" role="alert">{_ERROR_ICON}{escape(error)}</p>'


def _safe_next(value: str | None) -> str:
    """只允许站内路径，挡掉开放重定向和属性注入。"""
    text = (value or "").strip()
    if (
        not text.startswith("/")
        or text.startswith("//")
        or "\\" in text
        or any(ord(char) < 32 for char in text)
    ):
        return "/workspace"
    return text


def _login_page(
    next_path: str, error: str = "", username: str = "", registration_open: bool = True
) -> str:
    register_link = (
        '<p class="switch">还没有账号？<a href="/register">注册一个</a></p>'
        if registration_open
        else ""
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>登录 · 个人工作台</title>
  <script>try{{var t=localStorage.getItem("ws-theme");if(t)document.documentElement.dataset.theme=t}}catch(e){{}}</script>
  <style>{_AUTH_CSS}</style>
</head>
<body>
  <div class="grid"></div>
    <button class="theme-toggle" id="theme-toggle" aria-label="切换深浅模式" title="切换深浅模式">
      <svg viewBox="0 0 24 24"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/></svg>
    </button>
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
        <input id="username" name="username" value="{escape(username, quote=True)}" required
               autocomplete="username" placeholder="输入用户名" />
      </div>
      <label for="password">密码</label>
      <div class="field">
        <input id="password" type="password" name="password" required
               autocomplete="current-password" placeholder="输入密码" />
        <button class="toggle" type="button" id="toggle" aria-label="显示密码">{_EYE_ICON}</button>
      </div>
      <input type="hidden" name="next" value="{escape(next_path, quote=True)}" />
      <button class="submit" type="submit">登录{_ARROW_ICON}</button>
    </form>
    {register_link}
    <footer><span class="dot"></span>数据保存在你自己的服务器</footer>
  </main>
  <script>{_PASSWORD_SCRIPT}</script>
</body>
</html>"""


def _register_page(
    error: str = "", username: str = "", display_name: str = "", closed: bool = False
) -> str:
    form = (
        ""
        if closed
        else f"""    <form method="post" action="/register">
      <label for="username">用户名</label>
      <div class="field plain">
        <input id="username" name="username" value="{escape(username, quote=True)}" required minlength="3"
               maxlength="32" pattern="[a-z0-9][a-z0-9_-]{{2,31}}" autocomplete="username"
               placeholder="3-32 位小写字母、数字、_ 或 -" />
      </div>
      <label for="display_name">显示名称（可选）</label>
      <div class="field plain">
        <input id="display_name" name="display_name" value="{escape(display_name, quote=True)}" maxlength="64"
               autocomplete="nickname" placeholder="用于页面右上角显示" />
      </div>
      <label for="password">密码</label>
      <div class="field">
        <input id="password" type="password" name="password" required minlength="10"
               autocomplete="new-password" placeholder="至少 10 位，含字母和数字" />
        <button class="toggle" type="button" id="toggle" aria-label="显示密码">{_EYE_ICON}</button>
      </div>
      <button class="submit" type="submit">注册并进入{_ARROW_ICON}</button>
    </form>"""
    )
    script = "" if closed else f"  <script>{_PASSWORD_SCRIPT}</script>"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>注册 · 个人工作台</title>
  <script>try{{var t=localStorage.getItem("ws-theme");if(t)document.documentElement.dataset.theme=t}}catch(e){{}}</script>
  <style>{_AUTH_CSS}</style>
</head>
<body>
  <div class="grid"></div>
    <button class="theme-toggle" id="theme-toggle" aria-label="切换深浅模式" title="切换深浅模式">
      <svg viewBox="0 0 24 24"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/></svg>
    </button>
  <main>
    <div class="brand">
      {_MARK}
      <div class="brand-text"><strong>个人工作台</strong><span>Workspace</span></div>
    </div>
    <h1>创建账号</h1>
    <p class="sub">注册后即可开始使用，数据只属于你自己。</p>
    {_error_block(error)}
{form}
    <p class="switch">已有账号？<a href="/login">直接登录</a></p>
    <footer><span class="dot"></span>数据保存在你自己的服务器</footer>
  </main>
{script}
</body>
</html>"""


def _workspace_page(
    username: str,
    display_name: str,
    shortcuts: dict[str, str],
    avatar: str = "",
) -> str:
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
       data-platform="standalone"
       data-username="{escape(display_name or username, quote=True)}"
       data-avatar="{escape(avatar, quote=True)}"
       data-collapse-shortcut="{escape(shortcuts['collapse'], quote=True)}"
       data-quick-todo-shortcut="{escape(shortcuts['quick_todo'], quote=True)}"
       data-search-shortcut="{escape(shortcuts['search'], quote=True)}"
       data-prev-nav-shortcut="{escape(shortcuts['prev_nav'], quote=True)}"
       data-next-nav-shortcut="{escape(shortcuts['next_nav'], quote=True)}"></div>
  <script type="module" src="{ASSET_PREFIX}/workspace.js"></script>
</body>
</html>"""


@dataclass(frozen=True)
class LegacyUser:
    """旧单令牌通道没有用户行，页面按管理员处理，与 API 侧 identity 一致。"""

    username: str
    display_name: str
    role: str = "admin"


async def resolve_user(request: Request):
    """按 Cookie 解析当前登录用户；兼容旧的单令牌 Cookie。"""
    raw = request.cookies.get(SESSION_COOKIE) or request.cookies.get(LEGACY_COOKIE)
    if not raw:
        return None
    settings = request.app.state.settings
    if settings.workspace_token and secrets.compare_digest(raw, settings.workspace_token):
        return LegacyUser(settings.workspace_owner, settings.workspace_owner)
    async with request.app.state.db.sessionmaker() as session:
        return await auth_service.resolve_session(session, raw)


async def _shortcuts(request: Request, owner: str) -> dict[str, str]:
    """快捷键存在用户设置里，页面渲染时注入到 dataset。"""
    from app.modules.settings import service as settings_service

    async with request.app.state.db.sessionmaker() as session:
        view = await settings_service.get_settings(session, owner)
    return {
        "collapse": view.collapse_shortcut,
        "quick_todo": view.quick_todo_shortcut,
        "search": view.search_shortcut,
        "prev_nav": view.prev_nav_shortcut,
        "next_nav": view.next_nav_shortcut,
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
    user = await resolve_user(request)
    if user is None:
        return RedirectResponse("/login?next=/workspace", status_code=302)
    shortcuts = await _shortcuts(request, user.username)
    return HTMLResponse(
        _workspace_page(
            user.username,
            user.display_name,
            shortcuts,
            getattr(user, "avatar", "") or "",
        )
    )


@router.get("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_form(request: Request, next: str = "/workspace") -> HTMLResponse:
    user = await resolve_user(request)
    if user is not None:
        return RedirectResponse("/workspace", status_code=302)
    return HTMLResponse(
        _login_page(
            _safe_next(next),
            registration_open=server_settings.registration_enabled(
                request.app.state.settings
            ),
        )
    )


@router.post("/login", include_in_schema=False)
async def login(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    next: str = Form("/workspace"),
):
    target = _safe_next(next)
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
            _login_page(
                target,
                error.message,
                username,
                registration_open=server_settings.registration_enabled(
                    request.app.state.settings
                ),
            ),
            status_code=error.status_code,
        )
    response = RedirectResponse(target, status_code=303)
    _set_session_cookie(response, request, raw)
    return response


@router.get("/register", response_class=HTMLResponse, include_in_schema=False)
async def register_form(request: Request) -> HTMLResponse:
    if not server_settings.registration_enabled(request.app.state.settings):
        return HTMLResponse(
            _register_page("注册已关闭", closed=True), status_code=403
        )
    return HTMLResponse(_register_page())


@router.post("/register", include_in_schema=False)
async def register(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    display_name: str = Form(""),
):
    if not server_settings.registration_enabled(request.app.state.settings):
        return HTMLResponse(
            _register_page("注册已关闭", username, display_name, closed=True),
            status_code=403,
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
