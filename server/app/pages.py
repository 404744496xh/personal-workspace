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
    error_html = (
        f'<p class="error" role="alert"><svg viewBox="0 0 20 20" aria-hidden="true">'
        f'<path d="M10 2.5a7.5 7.5 0 1 1 0 15 7.5 7.5 0 0 1 0-15Zm0 3.8a1 1 0 0 0-1 1v3.2a1 1 0 1 0 2 0V7.3a1 1 0 0 0-1-1Zm0 7.6a1.1 1.1 0 1 0 0 2.2 1.1 1.1 0 0 0 0-2.2Z"/>'
        f"</svg>{error}</p>"
        if error
        else ""
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>登录 · 个人工作台</title>
  <style>
    :root {{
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
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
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
      }}
    }}
    * {{ box-sizing: border-box; }}
    html, body {{ height: 100%; }}
    body {{
      margin: 0;
      display: grid;
      place-items: center;
      padding: 24px;
      background: var(--bg);
      color: var(--text);
      font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", "PingFang SC",
        "Microsoft YaHei", sans-serif;
      -webkit-font-smoothing: antialiased;
      overflow: hidden;
    }}
    /* 背景光斑 + 细网格，避免纯色发空 */
    body::before,
    body::after {{
      content: "";
      position: fixed;
      border-radius: 999px;
      filter: blur(10px);
      pointer-events: none;
    }}
    body::before {{
      width: 520px; height: 520px; left: -140px; top: -160px;
      background: radial-gradient(circle, var(--glow-1), transparent 68%);
    }}
    body::after {{
      width: 560px; height: 560px; right: -180px; bottom: -200px;
      background: radial-gradient(circle, var(--glow-2), transparent 68%);
    }}
    .grid {{
      position: fixed; inset: 0; pointer-events: none;
      background-image:
        linear-gradient(to right, rgb(0 0 0 / 0.035) 1px, transparent 1px),
        linear-gradient(to bottom, rgb(0 0 0 / 0.035) 1px, transparent 1px);
      background-size: 56px 56px;
      mask-image: radial-gradient(circle at 50% 45%, black, transparent 72%);
    }}
    @media (prefers-color-scheme: dark) {{
      .grid {{
        background-image:
          linear-gradient(to right, rgb(255 255 255 / 0.04) 1px, transparent 1px),
          linear-gradient(to bottom, rgb(255 255 255 / 0.04) 1px, transparent 1px);
      }}
    }}
    main {{
      position: relative;
      width: min(392px, 100%);
      padding: 36px 32px 30px;
      border-radius: 24px;
      background: var(--card);
      border: 1px solid var(--card-border);
      box-shadow: var(--shadow);
      backdrop-filter: blur(18px) saturate(1.2);
      animation: rise 0.5s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}
    @keyframes rise {{
      from {{ opacity: 0; transform: translateY(14px) scale(0.99); }}
      to {{ opacity: 1; transform: none; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      main {{ animation: none; }}
    }}
    .brand {{ display: flex; align-items: center; gap: 12px; margin-bottom: 26px; }}
    .mark {{
      width: 44px; height: 44px; border-radius: 13px; flex: none;
      display: grid; place-items: center;
      background: linear-gradient(140deg, var(--accent), var(--accent-2));
      box-shadow: 0 10px 24px -8px rgb(37 99 235 / 0.55);
    }}
    .mark svg {{ width: 22px; height: 22px; fill: #fff; }}
    .brand-text {{ line-height: 1.2; }}
    .brand-text strong {{ display: block; font-size: 15px; letter-spacing: 0.01em; }}
    .brand-text span {{
      font-size: 11px; letter-spacing: 0.18em; text-transform: uppercase; color: var(--muted);
    }}
    h1 {{ margin: 0 0 8px; font-size: 24px; letter-spacing: -0.02em; }}
    .sub {{ margin: 0 0 26px; font-size: 14px; line-height: 1.6; color: var(--muted); }}
    label {{ display: block; font-size: 13px; font-weight: 600; margin-bottom: 8px; }}
    .field {{ position: relative; }}
    .field input {{
      width: 100%;
      height: 46px;
      padding: 0 46px 0 14px;
      font-size: 15px;
      color: var(--text);
      background: var(--field);
      border: 1px solid var(--field-border);
      border-radius: 12px;
      outline: none;
      transition: border-color 0.15s, box-shadow 0.15s, background 0.15s;
    }}
    .field input::placeholder {{ color: var(--muted); opacity: 0.75; }}
    .field input:focus {{
      border-color: var(--accent);
      box-shadow: 0 0 0 4px var(--ring);
      background: transparent;
    }}
    .toggle {{
      position: absolute; right: 6px; top: 6px;
      width: 34px; height: 34px;
      display: grid; place-items: center;
      border: 0; border-radius: 9px;
      background: transparent; color: var(--muted); cursor: pointer;
    }}
    .toggle:hover {{ background: rgb(127 127 127 / 0.12); color: var(--text); }}
    .toggle svg {{ width: 18px; height: 18px; fill: currentColor; }}
    button.submit {{
      margin-top: 20px;
      width: 100%; height: 46px;
      display: inline-flex; align-items: center; justify-content: center; gap: 8px;
      border: 0; border-radius: 12px;
      font-size: 15px; font-weight: 600; color: #fff;
      background: linear-gradient(120deg, var(--accent), var(--accent-2));
      box-shadow: 0 14px 30px -14px rgb(37 99 235 / 0.65);
      cursor: pointer;
      transition: transform 0.15s, box-shadow 0.15s, filter 0.15s;
    }}
    button.submit:hover {{ transform: translateY(-1px); filter: brightness(1.05); }}
    button.submit:active {{ transform: translateY(0); }}
    button.submit:focus-visible {{ outline: none; box-shadow: 0 0 0 4px var(--ring); }}
    button.submit svg {{ width: 17px; height: 17px; fill: currentColor; }}
    .error {{
      display: flex; align-items: center; gap: 8px;
      margin: 0 0 18px; padding: 10px 12px;
      font-size: 13px; color: var(--danger);
      background: rgb(220 38 38 / 0.08);
      border: 1px solid rgb(220 38 38 / 0.18);
      border-radius: 10px;
    }}
    .error svg {{ width: 16px; height: 16px; flex: none; fill: currentColor; }}
    footer {{
      margin-top: 24px; padding-top: 18px;
      border-top: 1px solid var(--card-border);
      display: flex; align-items: center; gap: 7px;
      font-size: 12px; color: var(--muted);
    }}
    footer .dot {{
      width: 6px; height: 6px; border-radius: 50%;
      background: #22c55e; box-shadow: 0 0 0 3px rgb(34 197 94 / 0.18);
    }}
    @media (max-width: 420px) {{
      main {{ padding: 28px 22px 24px; border-radius: 20px; }}
      h1 {{ font-size: 21px; }}
    }}
  </style>
</head>
<body>
  <div class="grid"></div>
  <main>
    <div class="brand">
      <div class="mark" aria-hidden="true">
        <svg viewBox="0 0 24 24"><path d="M4 4h6v6H4V4zm10 0h6v6h-6V4zM4 14h6v6H4v-6zm10 0h6v6h-6v-6z"/></svg>
      </div>
      <div class="brand-text">
        <strong>个人工作台</strong>
        <span>Workspace</span>
      </div>
    </div>

    <h1>欢迎回来</h1>
    <p class="sub">输入访问令牌，继续管理你的待办、项目与文档。</p>
    {error_html}

    <form method="post" action="/login" autocomplete="on">
      <label for="token">访问令牌</label>
      <div class="field">
        <input id="token" type="password" name="token" autofocus required
               autocomplete="current-password" placeholder="输入访问令牌" />
        <button class="toggle" type="button" id="toggle" aria-label="显示令牌">
          <svg viewBox="0 0 24 24"><path d="M12 5c-5 0-9 4.5-10 7 1 2.5 5 7 10 7s9-4.5 10-7c-1-2.5-5-7-10-7Zm0 11.5a4.5 4.5 0 1 1 0-9 4.5 4.5 0 0 1 0 9Zm0-2.2a2.3 2.3 0 1 0 0-4.6 2.3 2.3 0 0 0 0 4.6Z"/></svg>
        </button>
      </div>
      <input type="hidden" name="next" value="{next_path}" />
      <button class="submit" type="submit">
        进入工作台
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13.2 5.3a1 1 0 0 1 1.4 0l6 6a1 1 0 0 1 0 1.4l-6 6a1 1 0 0 1-1.4-1.4L17.6 13H4a1 1 0 1 1 0-2h13.6l-4.4-4.3a1 1 0 0 1 0-1.4Z"/></svg>
      </button>
    </form>

    <footer><span class="dot"></span>数据保存在你自己的服务器</footer>
  </main>
  <script>
    const input = document.getElementById('token');
    const toggle = document.getElementById('toggle');
    toggle.addEventListener('click', () => {{
      const visible = input.type === 'text';
      input.type = visible ? 'password' : 'text';
      toggle.setAttribute('aria-label', visible ? '显示令牌' : '隐藏令牌');
      input.focus();
    }});
  </script>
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
