"""管理后台页面：用户、调用日志、接口调试。

布局参考主流后台（shadcn/Tabler/Vercel）：固定侧栏 + 顶栏 + 卡片；
用户操作走行尾菜单和弹窗，日志用右侧抽屉看详情，调试台左右分栏。
原生 HTML/JS，不引入构建。
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.pages import resolve_user

router = APIRouter()

_CSS = """
:root {
  color-scheme: light;
  --bg: light-dark(#f5f7f8, #0a0f10);
  --card: light-dark(#ffffff, #11171a);
  --card-2: light-dark(#f1f4f6, #161e21);
  --border: light-dark(#e2e8f0, #243034);
  --text: light-dark(#0f172a, #f1f5f9);
  --muted: light-dark(#64748b, #94a3b8);
  --soft: light-dark(#94a3b8, #64748b);
  --accent: light-dark(#0f766e, #2dd4bf);
  --accent-weak: light-dark(rgb(15 118 110 / 0.10), rgb(45 212 191 / 0.16));
  --ok: light-dark(#16a34a, #4ade80);
  --warn: light-dark(#d97706, #fbbf24);
  --err: light-dark(#dc2626, #f87171);
  --info: light-dark(#0d9488, #5eead4);
  --code: light-dark(#f1f5f9, #0d1214);
  --shadow-color: light-dark(rgb(15 23 42 / 0.06), rgb(0 0 0 / 0.5));
  --shadow: 0 1px 2px var(--shadow-color);
  --overlay: light-dark(rgb(15 23 42 / 0.45), rgb(0 0 0 / 0.6));
}
:root[data-theme="light"] { color-scheme: light; }
:root[data-theme="dark"] { color-scheme: dark; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) { color-scheme: dark; }
}
* { box-sizing: border-box; }
html, body { height: 100%; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 14px/1.5 Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
  -webkit-font-smoothing: antialiased;
}
a { color: inherit; }
.mono { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }
.tnum { font-variant-numeric: tabular-nums; }
.muted { color: var(--muted); }
.soft { color: var(--soft); }

/* 布局 */
.shell { display: flex; min-height: 100vh; }
.sidebar {
  width: 240px; flex: none; position: sticky; top: 0; height: 100vh;
  display: flex; flex-direction: column; gap: 6px; padding: 16px 12px;
  background: var(--card); border-right: 1px solid var(--border);
}
.brand { display: flex; align-items: center; gap: 10px; padding: 6px 8px 18px; }
.brand .mark {
  width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center;
  background: linear-gradient(140deg, #0d9488, #0f766e);
  box-shadow: 0 8px 18px -8px rgb(13 148 136 / 0.55);
}
.brand .mark svg { width: 18px; height: 18px; fill: #fff; }
.brand b { display: block; font-size: 14px; letter-spacing: 0.01em; }
.brand span { display: block; font-size: 10px; letter-spacing: 0.16em; color: var(--soft); text-transform: uppercase; }
.nav { display: flex; flex-direction: column; gap: 2px; }
.nav button {
  display: flex; align-items: center; gap: 10px; width: 100%; padding: 9px 10px;
  border: 0; border-radius: 8px; background: transparent; color: var(--muted);
  font: inherit; font-size: 13px; font-weight: 500; text-align: left; cursor: pointer;
}
.nav button svg { width: 17px; height: 17px; fill: none; stroke: currentColor; stroke-width: 1.6; }
.nav button:hover { background: var(--card-2); color: var(--text); }
.nav button.active { background: var(--accent-weak); color: var(--accent); }
.sidebar .spacer { flex: 1; }
.sidebar .foot { border-top: 1px solid var(--border); padding-top: 10px; display: flex; flex-direction: column; gap: 2px; }
.sidebar .foot a, .sidebar .foot span {
  display: flex; align-items: center; gap: 8px; padding: 8px 10px;
  border-radius: 8px; color: var(--muted); font-size: 12px; text-decoration: none;
}
.sidebar .foot a:hover { background: var(--card-2); color: var(--text); }
.sidebar .who { display: flex; align-items: center; gap: 8px; padding: 8px 10px; font-size: 12px; color: var(--muted); }
.avatar {
  width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center;
  background: linear-gradient(140deg, #0d9488, #0f766e); color: #fff;
  font-size: 11px; font-weight: 700; flex: none;
}
.main { flex: 1; min-width: 0; display: flex; flex-direction: column; }
.topbar {
  height: 60px; flex: none; display: flex; align-items: center; gap: 12px;
  padding: 0 24px; border-bottom: 1px solid var(--border);
  background: color-mix(in srgb, var(--bg) 82%, transparent);
  backdrop-filter: blur(10px); position: sticky; top: 0; z-index: 20;
}
.topbar h1 { margin: 0; font-size: 15px; font-weight: 600; letter-spacing: -0.01em; }
.topbar p { margin: 1px 0 0; font-size: 12px; color: var(--muted); }
.topbar .spacer { flex: 1; }
.chip {
  display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px;
  border: 1px solid var(--border); border-radius: 999px; font-size: 12px; color: var(--muted);
  background: var(--card);
}
.chip .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--ok); }
.content { flex: 1; padding: 22px 24px 40px; max-width: 1400px; width: 100%; margin: 0 auto; }

/* 统计卡片 */
.stats { display: grid; gap: 12px; grid-template-columns: repeat(4, minmax(0, 1fr)); margin-bottom: 18px; }
.stat {
  background: var(--card); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px 18px; box-shadow: var(--shadow);
}
.stat .label { font-size: 12px; color: var(--muted); }
.stat .value { margin-top: 6px; font-size: 26px; font-weight: 600; letter-spacing: -0.02em; }
.stat .hint { margin-top: 2px; font-size: 11px; color: var(--soft); }

/* 卡片与表格 */
.card {
  background: var(--card); border: 1px solid var(--border); border-radius: 12px;
  box-shadow: var(--shadow); overflow: hidden;
}
.card-head {
  display: flex; flex-wrap: wrap; align-items: center; gap: 10px;
  padding: 14px 16px; border-bottom: 1px solid var(--border);
}
.card-head h2 { margin: 0; font-size: 14px; font-weight: 600; }
.card-head .spacer { flex: 1; }
.card-head .toolbar { flex: 1 1 100%; justify-content: flex-end; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th {
  height: 40px; padding: 0 14px; text-align: left; font-size: 11px; font-weight: 500;
  letter-spacing: 0.04em; text-transform: uppercase; color: var(--soft);
  background: var(--card-2); border-bottom: 1px solid var(--border); white-space: nowrap;
}
td { height: 52px; padding: 8px 14px; border-bottom: 1px solid var(--border); vertical-align: middle; }
tr:last-child td { border-bottom: 0; }
tbody tr:hover { background: var(--card-2); }
td.right, th.right { text-align: right; }
td.nowrap, th.nowrap { white-space: nowrap; }
.user-cell { display: flex; align-items: center; gap: 10px; min-width: 0; }
.user-cell b { display: block; font-size: 13px; font-weight: 600; }
.user-cell small { display: block; font-size: 11px; color: var(--muted); }

/* 徽标 */
.badge, .pill {
  display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px;
  border-radius: 999px; font-size: 11px; font-weight: 500; white-space: nowrap;
  border: 1px solid transparent;
}
.badge.admin { color: var(--accent); background: var(--accent-weak); }
.badge.member { color: var(--muted); background: color-mix(in srgb, var(--muted) 12%, transparent); }
.badge.on { color: var(--ok); background: color-mix(in srgb, var(--ok) 12%, transparent); }
.badge.off { color: var(--err); background: color-mix(in srgb, var(--err) 12%, transparent); }
.pill.s2 { color: var(--ok); background: color-mix(in srgb, var(--ok) 12%, transparent); }
.pill.s3 { color: var(--info); background: color-mix(in srgb, var(--info) 12%, transparent); }
.pill.s4 { color: var(--warn); background: color-mix(in srgb, var(--warn) 14%, transparent); }
.pill.s5 { color: var(--err); background: color-mix(in srgb, var(--err) 13%, transparent); }
.method {
  display: inline-block; min-width: 54px; text-align: center; padding: 2px 6px;
  border-radius: 6px; font-size: 11px; font-weight: 600; font-family: ui-monospace, Consolas, monospace;
}
.method.GET { color: var(--info); background: color-mix(in srgb, var(--info) 12%, transparent); }
.method.POST { color: var(--ok); background: color-mix(in srgb, var(--ok) 12%, transparent); }
.method.PUT { color: var(--warn); background: color-mix(in srgb, var(--warn) 14%, transparent); }
.method.PATCH { color: var(--muted); background: color-mix(in srgb, var(--muted) 13%, transparent); }
.method.DELETE { color: var(--err); background: color-mix(in srgb, var(--err) 12%, transparent); }

/* 控件 */
input, select, textarea {
  font: inherit; color: var(--text); background: var(--card-2);
  border: 1px solid var(--border); border-radius: 8px; padding: 7px 10px; min-height: 34px;
}
input::placeholder, textarea::placeholder { color: var(--soft); }
input:focus, select:focus, textarea:focus { outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-weak); }
select { cursor: pointer; }
.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  min-height: 34px; padding: 0 14px; border-radius: 8px; border: 1px solid transparent;
  font: inherit; font-size: 13px; font-weight: 500; cursor: pointer; white-space: nowrap;
}
.btn.primary { background: var(--text); color: var(--bg); }
.btn.primary:hover { opacity: 0.88; }
.btn.ghost { background: var(--card); border-color: var(--border); color: var(--text); }
.btn.ghost:hover { background: var(--card-2); }
.btn.danger { background: var(--err); color: #fff; }
.btn.danger:hover { opacity: 0.9; }
.btn:disabled { opacity: 0.45; cursor: not-allowed; }
.toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.toolbar input[type="search"], .toolbar input[type="text"] { flex: 0 1 220px; min-width: 150px; }
.switch { display: inline-flex; align-items: center; gap: 7px; font-size: 12px; color: var(--muted); cursor: pointer; user-select: none; }
.switch input { display: none; }
.switch .track {
  width: 32px; height: 18px; border-radius: 999px; background: var(--border); position: relative;
  transition: background 0.15s;
}
.switch .track::after {
  content: ""; position: absolute; top: 2px; left: 2px; width: 14px; height: 14px;
  border-radius: 50%; background: #fff; transition: transform 0.15s;
  box-shadow: 0 1px 2px rgb(0 0 0 / 0.25);
}
.switch input:checked + .track { background: var(--ok); }
.switch input:checked + .track::after { transform: translateX(14px); }

/* 行尾菜单 */
.menu { position: relative; display: inline-block; }
.menu > summary {
  list-style: none; width: 28px; height: 28px; display: grid; place-items: center;
  border-radius: 7px; color: var(--muted); cursor: pointer; border: 1px solid transparent;
}
.menu > summary::-webkit-details-marker { display: none; }
.menu > summary:hover { background: var(--card-2); border-color: var(--border); color: var(--text); }
.menu[open] > summary { background: var(--card-2); border-color: var(--border); }
.menu-pop {
  position: absolute; right: 0; top: 34px; z-index: 30; width: 168px; padding: 5px;
  background: var(--card); border: 1px solid var(--border); border-radius: 10px;
  box-shadow: 0 12px 28px -12px rgb(0 0 0 / 0.35);
}
.menu-pop button {
  display: block; width: 100%; padding: 7px 10px; border: 0; border-radius: 7px;
  background: transparent; color: var(--text); font: inherit; font-size: 12px; text-align: left; cursor: pointer;
}
.menu-pop button:hover { background: var(--card-2); }
.menu-pop button.danger { color: var(--err); }

/* 空状态 */
.empty { padding: 56px 16px; text-align: center; color: var(--muted); font-size: 13px; }
.empty .icon {
  width: 40px; height: 40px; margin: 0 auto 10px; border-radius: 12px;
  background: var(--card-2); border: 1px solid var(--border); display: grid; place-items: center;
}
.empty .icon svg { width: 20px; height: 20px; stroke: var(--soft); fill: none; stroke-width: 1.5; }

/* 抽屉 */
.overlay {
  position: fixed; inset: 0; background: var(--overlay); opacity: 0; pointer-events: none;
  transition: opacity 0.18s; z-index: 40;
}
.overlay.open { opacity: 1; pointer-events: auto; }
.drawer {
  position: fixed; top: 0; right: 0; height: 100vh; width: min(440px, 100vw);
  background: var(--card); border-left: 1px solid var(--border); z-index: 50;
  transform: translateX(100%); transition: transform 0.2s ease; display: flex; flex-direction: column;
}
.drawer.open { transform: none; }
.drawer header { display: flex; align-items: center; gap: 10px; padding: 16px 18px; border-bottom: 1px solid var(--border); }
.drawer header h3 { margin: 0; font-size: 14px; }
.drawer header .spacer { flex: 1; }
.drawer .body { flex: 1; overflow: auto; padding: 16px 18px; }
.drawer dl { margin: 0; }
.drawer .row { display: grid; grid-template-columns: 88px 1fr; gap: 8px; padding: 8px 0; border-bottom: 1px dashed var(--border); font-size: 12px; }
.drawer .row:last-child { border-bottom: 0; }
.drawer .row dt { color: var(--muted); }
.drawer .row dd { margin: 0; word-break: break-all; }
.icon-btn {
  width: 28px; height: 28px; display: grid; place-items: center; border-radius: 7px;
  border: 1px solid transparent; background: transparent; color: var(--muted); cursor: pointer;
}
.icon-btn:hover { background: var(--card-2); border-color: var(--border); color: var(--text); }
.icon-btn svg { width: 15px; height: 15px; stroke: currentColor; fill: none; stroke-width: 1.7; }

/* 弹窗 */
.modal {
  position: fixed; inset: 0; z-index: 60; display: none; place-items: center;
  background: var(--overlay); padding: 20px;
}
.modal.open { display: grid; }
.modal .panel {
  width: min(440px, 100%); background: var(--card); border: 1px solid var(--border);
  border-radius: 14px; box-shadow: 0 24px 60px -20px rgb(0 0 0 / 0.45);
}
.modal .panel header { padding: 18px 20px 0; }
.modal .panel h3 { margin: 0; font-size: 15px; }
.modal .panel p { margin: 6px 0 0; font-size: 12px; color: var(--muted); line-height: 1.6; }
.modal .panel .fields { padding: 16px 20px 4px; display: grid; gap: 12px; }
.modal .panel .fields label { display: grid; gap: 5px; font-size: 12px; font-weight: 500; color: var(--muted); }
.modal .panel footer { display: flex; justify-content: flex-end; gap: 8px; padding: 14px 20px 18px; }

/* 接口调试 */
.console { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); gap: 12px; align-items: start; }
.console .card { min-width: 0; }
.console .card-body { padding: 16px; }
.request-line { display: flex; gap: 8px; }
.request-line select { width: 96px; flex: none; font-weight: 600; }
.request-line input { flex: 1; min-width: 0; font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
.console textarea {
  width: 100%; min-height: 220px; margin-top: 10px; resize: vertical;
  font-family: ui-monospace, Consolas, monospace; font-size: 12px; line-height: 1.55;
}
.console .actions { display: flex; align-items: center; gap: 8px; margin-top: 10px; }
.console .actions .spacer { flex: 1; }
.history { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; }
.history button {
  max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  border: 1px solid var(--border); background: var(--card-2); border-radius: 7px;
  padding: 4px 8px; font-size: 11px; color: var(--muted); cursor: pointer;
}
.history button:hover { color: var(--text); border-color: var(--accent); }
.response-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 10px; font-size: 12px; color: var(--muted); }
.tabs { display: inline-flex; gap: 2px; padding: 2px; border: 1px solid var(--border); border-radius: 8px; background: var(--card-2); }
.tabs button {
  border: 0; background: transparent; color: var(--muted); font: inherit; font-size: 11px;
  padding: 4px 10px; border-radius: 6px; cursor: pointer;
}
.tabs button.active { background: var(--card); color: var(--text); box-shadow: var(--shadow); }
pre {
  margin: 0; padding: 12px; background: var(--code); border: 1px solid var(--border);
  border-radius: 9px; font-size: 12px; line-height: 1.55; overflow: auto; max-height: 460px;
  font-family: ui-monospace, Consolas, monospace;
}

/* 提示 */
.toasts { position: fixed; top: 16px; right: 16px; z-index: 80; display: flex; flex-direction: column; gap: 8px; }
.toast {
  min-width: 200px; max-width: 320px; padding: 9px 12px; border-radius: 9px;
  background: var(--card); border: 1px solid var(--border); box-shadow: 0 10px 30px -12px rgb(0 0 0 / 0.4);
  font-size: 12px; animation: rise 0.2s ease both;
}
.toast.ok { border-color: color-mix(in srgb, var(--ok) 40%, var(--border)); }
.toast.err { border-color: color-mix(in srgb, var(--err) 40%, var(--border)); }
@keyframes rise { from { opacity: 0; transform: translateY(-6px); } to { opacity: 1; transform: none; } }

/* 响应式 */
@media (max-width: 1080px) {
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .console { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 820px) {
  .shell { flex-direction: column; }
  .sidebar {
    width: 100%; height: auto; position: static; flex-direction: row; align-items: center;
    gap: 6px; padding: 10px 12px; border-right: 0; border-bottom: 1px solid var(--border);
    overflow-x: auto;
  }
  .brand { padding: 0 8px 0 0; }
  .brand span { display: none; }
  .nav { flex-direction: row; }
  .nav button { white-space: nowrap; }
  .sidebar .spacer, .sidebar .foot .who { display: none; }
  .sidebar .foot { border-top: 0; padding-top: 0; flex-direction: row; }
  .sidebar .foot span { display: none; }
  .topbar { padding: 0 16px; }
  .content { padding: 16px; }
  th, td { padding-left: 10px; padding-right: 10px; }
}
"""

_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>管理后台 · 个人工作台</title>
  <script>try{var t=localStorage.getItem("ws-theme");if(t)document.documentElement.dataset.theme=t}catch(e){}</script>
  <style>__CSS__</style>
</head>
<body>
  <div class="shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="mark" aria-hidden="true">
          <svg viewBox="0 0 24 24"><path d="M4 4h6v6H4V4zm10 0h6v6h-6V4zM4 14h6v6H4v-6zm10 0h6v6h-6v-6z"/></svg>
        </div>
        <div><b>管理后台</b><span>Workspace</span></div>
      </div>
      <nav class="nav" aria-label="后台导航">
        <button data-tab="users" class="active">
          <svg viewBox="0 0 24 24"><circle cx="9" cy="8" r="3.2"/><path d="M3.5 19c.7-3 3-4.8 5.5-4.8s4.8 1.8 5.5 4.8"/><path d="M16 8.2a2.6 2.6 0 1 1 0 5.2M17.5 19c-.2-1.6-.8-2.9-1.7-3.8"/></svg>
          用户管理
        </button>
        <button data-tab="logs">
          <svg viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h10"/></svg>
          调用日志
        </button>
        <button data-tab="call">
          <svg viewBox="0 0 24 24"><path d="M8 9l-3 3 3 3M16 9l3 3-3 3M13.5 6l-3 12"/></svg>
          接口调试
        </button>
      </nav>
      <div class="spacer"></div>
      <div class="foot">
        <div class="who"><span class="avatar">__INITIAL__</span><span>__USERNAME__</span></div>
        <a href="/workspace">返回工作台</a>
        <a href="/logout">退出登录</a>
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <div>
          <h1 id="page-title">用户管理</h1>
          <p id="page-sub">账号、角色与停用状态</p>
        </div>
        <div class="spacer"></div>
        <button class="icon-btn" id="theme-toggle" title="切换深浅模式" aria-label="切换深浅模式">
          <svg viewBox="0 0 24 24"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/></svg>
        </button>
        <span class="chip"><span class="dot"></span>服务正常</span>
      </header>

      <main class="content">
        <section id="panel-users">
          <div class="stats">
            <div class="stat"><div class="label">用户总数</div><div class="value tnum" id="stat-users">-</div><div class="hint">含已停用</div></div>
            <div class="stat"><div class="label">管理员</div><div class="value tnum" id="stat-admins">-</div><div class="hint">可进入后台</div></div>
            <div class="stat"><div class="label">已停用</div><div class="value tnum" id="stat-disabled">-</div><div class="hint">会话已失效</div></div>
            <div class="stat"><div class="label">请求总数</div><div class="value tnum" id="stat-requests">-</div><div class="hint">本次启动以来</div></div>
          </div>

          <div class="card">
            <div class="card-head">
              <h2>用户列表</h2>
              <div class="spacer"></div>
              <div class="toolbar">
                <input type="search" id="user-search" placeholder="搜索用户名或显示名称" />
                <select id="user-role">
                  <option value="">全部角色</option>
                  <option value="admin">管理员</option>
                  <option value="member">成员</option>
                </select>
                <select id="user-status">
                  <option value="">全部状态</option>
                  <option value="on">正常</option>
                  <option value="off">已停用</option>
                </select>
                <button class="btn primary" id="open-create-user">新建用户</button>
              </div>
            </div>
            <div class="card-body">
              <table>
                <thead>
                  <tr><th>用户</th><th>角色</th><th>状态</th><th class="nowrap">最近登录</th><th class="right">操作</th></tr>
                </thead>
                <tbody id="user-rows"></tbody>
              </table>
              <div class="empty" id="user-empty" hidden>
                <div class="icon"><svg viewBox="0 0 24 24"><path d="M4 7h16M4 12h16M4 17h10"/></svg></div>
                没有匹配的用户
              </div>
            </div>
          </div>
        </section>

        <section id="panel-logs" hidden>
          <div class="stats">
            <div class="stat"><div class="label">请求数</div><div class="value tnum" id="log-total">-</div><div class="hint">最近 1000 条以内</div></div>
            <div class="stat"><div class="label">错误数</div><div class="value tnum" id="log-errors">-</div><div class="hint">状态码 ≥ 400</div></div>
            <div class="stat"><div class="label">平均耗时</div><div class="value tnum" id="log-avg">-</div><div class="hint">毫秒</div></div>
            <div class="stat"><div class="label">错误率</div><div class="value tnum" id="log-rate">-</div><div class="hint">错误 / 总数</div></div>
          </div>

          <div class="card">
            <div class="card-head">
              <h2>调用记录</h2>
              <div class="spacer"></div>
              <div class="toolbar">
                <label class="switch">
                  <input type="checkbox" id="live-toggle" />
                  <span class="track"></span>
                  实时
                </label>
                <select id="live-interval">
                  <option value="5">5 秒</option>
                  <option value="10">10 秒</option>
                  <option value="30">30 秒</option>
                </select>
                <select id="log-minutes">
                  <option value="15">最近 15 分钟</option>
                  <option value="60" selected>最近 1 小时</option>
                  <option value="1440">最近 24 小时</option>
                  <option value="0">全部</option>
                </select>
                <select id="log-method">
                  <option value="">全部方法</option>
                  <option>GET</option><option>POST</option><option>PUT</option><option>PATCH</option><option>DELETE</option>
                </select>
                <select id="log-status">
                  <option value="">全部状态</option>
                  <option value="2">2xx</option>
                  <option value="4">4xx</option>
                  <option value="5">5xx</option>
                </select>
                <input type="search" id="log-user" placeholder="按用户筛选" />
                <input type="search" id="log-path" placeholder="按路径筛选" />
                <button class="btn ghost" id="refresh-logs">刷新</button>
              </div>
            </div>
            <div class="card-body">
              <table>
                <thead>
                  <tr><th class="nowrap">时间</th><th>方法</th><th>路径</th><th class="nowrap">状态</th><th class="right nowrap">耗时</th><th>用户</th></tr>
                </thead>
                <tbody id="log-rows"></tbody>
              </table>
              <div class="empty" id="log-empty" hidden>
                <div class="icon"><svg viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h10"/></svg></div>
                当前筛选下没有记录
              </div>
            </div>
          </div>
          <p class="muted" style="font-size:12px;margin:10px 2px 0">
            日志保存在进程内存，最多 1000 条，重启后清空；点击一行查看详情。
          </p>
        </section>

        <section id="panel-call" hidden>
          <div class="console">
            <div class="card">
              <div class="card-head"><h2>请求</h2></div>
              <div class="card-body">
                <div class="request-line">
                  <select id="call-method">
                    <option>GET</option><option>POST</option><option>PUT</option>
                    <option>PATCH</option><option>DELETE</option>
                  </select>
                  <input id="call-path" value="/apis/api.workspace.halo.run/v1alpha1/projects" />
                </div>
                <textarea id="call-body" placeholder='请求体（JSON），GET 可留空：
{"title": "新项目"}'></textarea>
                <div class="actions">
                  <span class="muted" style="font-size:11px">仅可调用本站已注册接口</span>
                  <span class="spacer"></span>
                  <button class="btn ghost" id="format-body">格式化</button>
                  <button class="btn primary" id="send-call">发送</button>
                </div>
                <div class="history" id="call-history"></div>
              </div>
            </div>

            <div class="card">
              <div class="card-head">
                <h2>响应</h2>
                <div class="spacer"></div>
                <div class="tabs" id="response-tabs">
                  <button data-view="body" class="active">Body</button>
                  <button data-view="headers">Headers</button>
                </div>
                <button class="icon-btn" id="copy-response" title="复制响应" aria-label="复制响应">
                  <svg viewBox="0 0 24 24"><rect x="8" y="8" width="11" height="11" rx="2"/><path d="M6 15V6a2 2 0 0 1 2-2h8"/></svg>
                </button>
              </div>
              <div class="card-body">
                <div class="response-meta">
                  <span class="pill" id="resp-status">未发送</span>
                  <span id="resp-time" class="tnum">-</span>
                  <span id="resp-size" class="tnum">-</span>
                </div>
                <pre id="resp-body">等待请求…</pre>
                <pre id="resp-headers" hidden>—</pre>
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  </div>

  <!-- 新建用户 -->
  <div class="modal" id="modal-user">
    <div class="panel">
      <header><h3>新建用户</h3><p>用户名创建后不可修改，密码至少 10 位且含字母和数字。</p></header>
      <div class="fields">
        <label>用户名<input id="new-username" placeholder="3-32 位小写字母、数字、_ 或 -" /></label>
        <label>显示名称<input id="new-display" placeholder="可选，默认与用户名相同" /></label>
        <label>初始密码<input id="new-password" type="password" placeholder="至少 10 位，含字母和数字" /></label>
        <label>角色
          <select id="new-role"><option value="member">成员</option><option value="admin">管理员</option></select>
        </label>
      </div>
      <footer>
        <button class="btn ghost" data-close="modal-user">取消</button>
        <button class="btn primary" id="create-user">创建</button>
      </footer>
    </div>
  </div>

  <!-- 重置密码 -->
  <div class="modal" id="modal-reset">
    <div class="panel">
      <header><h3>重置密码</h3><p id="reset-hint">设置新密码后，该用户的所有会话会立即失效。</p></header>
      <div class="fields">
        <label>新密码<input id="reset-password" type="password" placeholder="至少 10 位，含字母和数字" /></label>
      </div>
      <footer>
        <button class="btn ghost" data-close="modal-reset">取消</button>
        <button class="btn danger" id="confirm-reset">确认重置</button>
      </footer>
    </div>
  </div>

  <!-- 通用确认 -->
  <div class="modal" id="modal-confirm">
    <div class="panel">
      <header><h3 id="confirm-title">确认操作</h3><p id="confirm-text"></p></header>
      <footer>
        <button class="btn ghost" data-close="modal-confirm">取消</button>
        <button class="btn danger" id="confirm-ok">确认</button>
      </footer>
    </div>
  </div>

  <div class="overlay" id="overlay"></div>
  <aside class="drawer" id="drawer" aria-label="日志详情">
    <header>
      <h3>请求详情</h3>
      <div class="spacer"></div>
      <button class="icon-btn" id="close-drawer" aria-label="关闭">
        <svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>
      </button>
    </header>
    <div class="body" id="drawer-body"></div>
  </aside>

  <div class="toasts" id="toasts"></div>
  <script>__SCRIPT__</script>
</body>
</html>"""

_SCRIPT = r"""
const state = {
  tab: 'users',
  users: [],
  logs: [],
  stats: null,
  live: false,
  timer: null,
  liveInterval: 5,
  resetTarget: null,
  confirmHandler: null,
  responseView: 'body',
  rawResponse: null,
};

const $ = (id) => document.getElementById(id);

const SUN_ICON = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/>'
  + '<path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4"/></svg>';
const MOON_ICON = '<svg viewBox="0 0 24 24"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/></svg>';

function preferredTheme() {
  const explicit = document.documentElement.dataset.theme;
  if (explicit) return explicit;
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function updateThemeIcon() {
  const dark = preferredTheme() === 'dark';
  const button = $('theme-toggle');
  if (!button) return;
  button.innerHTML = dark ? SUN_ICON : MOON_ICON;
  button.title = dark ? '切换到浅色模式' : '切换到深色模式';
}

function toggleTheme() {
  const next = preferredTheme() === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem('ws-theme', next); } catch {}
  updateThemeIcon();
}
const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[c]));

async function api(path, options = {}) {
  const response = await fetch(path, { credentials: 'same-origin', ...options });
  if (response.status === 401) {
    location.href = '/login?next=/admin';
    throw new Error('未登录');
  }
  const text = await response.text();
  let body = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = text; }
  if (!response.ok) {
    throw new Error(body?.error?.message || `请求失败（HTTP ${response.status}）`);
  }
  return body;
}

function toast(message, type = 'ok') {
  const node = document.createElement('div');
  node.className = 'toast ' + type;
  node.textContent = message;
  $('toasts').appendChild(node);
  setTimeout(() => node.remove(), 3200);
}

function openModal(id) { $(id).classList.add('open'); }
function closeModal(id) { $(id).classList.remove('open'); }

function askConfirm(title, text, onOk, confirmLabel = '确认') {
  $('confirm-title').textContent = title;
  $('confirm-text').textContent = text;
  $('confirm-ok').textContent = confirmLabel;
  state.confirmHandler = onOk;
  openModal('modal-confirm');
}

function switchTab(tab) {
  state.tab = tab;
  document.querySelectorAll('.nav button').forEach((button) => {
    button.classList.toggle('active', button.dataset.tab === tab);
  });
  $('panel-users').hidden = tab !== 'users';
  $('panel-logs').hidden = tab !== 'logs';
  $('panel-call').hidden = tab !== 'call';
  const titles = {
    users: ['用户管理', '账号、角色与停用状态'],
    logs: ['调用日志', '接口请求记录与错误排查'],
    call: ['接口调试', '以当前管理员身份调用本站接口'],
  };
  $('page-title').textContent = titles[tab][0];
  $('page-sub').textContent = titles[tab][1];
  if (tab === 'users') loadUsers().catch(() => {});
  if (tab === 'logs') loadLogs().catch(() => {});
  if (tab === 'call') loadHistory();
  if (state.timer) { clearInterval(state.timer); state.timer = null; }
  if (tab === 'logs' && state.live) startLive();
}

/* ---------------- 用户 ---------------- */

async function loadStats() {
  const stats = await api('/admin/api/stats');
  state.stats = stats;
  $('stat-users').textContent = stats.users.total;
  $('stat-admins').textContent = stats.users.admins;
  $('stat-disabled').textContent = stats.users.disabled;
  $('stat-requests').textContent = stats.requests.total;
}

function filteredUsers() {
  const keyword = $('user-search').value.trim().toLowerCase();
  const role = $('user-role').value;
  const status = $('user-status').value;
  return state.users.filter((user) => {
    if (keyword && !`${user.username} ${user.displayName}`.toLowerCase().includes(keyword)) return false;
    if (role && user.role !== role) return false;
    if (status === 'on' && user.disabled) return false;
    if (status === 'off' && !user.disabled) return false;
    return true;
  });
}

function renderUsers() {
  const rows = filteredUsers();
  $('user-empty').hidden = rows.length > 0;
  $('user-rows').innerHTML = rows.map((user) => `
    <tr>
      <td>
        <div class="user-cell">
          <span class="avatar">${esc((user.displayName || user.username).slice(0, 1).toUpperCase())}</span>
          <div><b>${esc(user.username)}</b><small>${esc(user.displayName)}</small></div>
        </div>
      </td>
      <td><span class="badge ${user.role}">${user.role === 'admin' ? '管理员' : '成员'}</span></td>
      <td><span class="badge ${user.disabled ? 'off' : 'on'}">${user.disabled ? '已停用' : '正常'}</span></td>
      <td class="nowrap mono" style="font-size:12px;color:var(--muted)">${esc((user.lastLoginAt || '-').slice(0, 19).replace('T', ' '))}</td>
      <td class="right">
        <details class="menu">
          <summary aria-label="更多操作">⋯</summary>
          <div class="menu-pop">
            <button data-action="toggle" data-id="${user.id}" data-disabled="${user.disabled}">
              ${user.disabled ? '启用账号' : '停用账号'}
            </button>
            <button data-action="role" data-id="${user.id}" data-role="${user.role}">
              ${user.role === 'admin' ? '设为成员' : '设为管理员'}
            </button>
            <button data-action="reset" data-id="${user.id}" data-name="${esc(user.username)}">重置密码</button>
          </div>
        </details>
      </td>
    </tr>`).join('');
}

async function loadUsers() {
  const [users] = await Promise.all([api('/admin/api/users'), loadStats()]);
  state.users = users;
  renderUsers();
}

async function createUser() {
  const payload = {
    username: $('new-username').value.trim(),
    password: $('new-password').value,
    displayName: $('new-display').value.trim(),
    role: $('new-role').value,
  };
  try {
    await api('/admin/api/users', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    closeModal('modal-user');
    $('new-username').value = '';
    $('new-password').value = '';
    $('new-display').value = '';
    toast('用户已创建');
    await loadUsers();
  } catch (error) {
    toast(error.message, 'err');
  }
}

function onUserAction(event) {
  const button = event.target.closest('button[data-action]');
  if (!button) return;
  const menu = button.closest('details');
  if (menu) menu.open = false;
  const id = button.dataset.id;
  if (button.dataset.action === 'toggle') {
    const disabling = button.dataset.disabled !== 'true';
    askConfirm(
      disabling ? '停用账号' : '启用账号',
      disabling ? '停用后该用户的所有会话会立即失效，且无法登录。' : '启用后该用户可以重新登录。',
      async () => {
        await api(`/admin/api/users/${id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ disabled: disabling }),
        });
        toast(disabling ? '账号已停用' : '账号已启用');
        await loadUsers();
      },
      disabling ? '停用' : '启用',
    );
  } else if (button.dataset.action === 'role') {
    const toAdmin = button.dataset.role !== 'admin';
    askConfirm(
      toAdmin ? '设为管理员' : '设为成员',
      toAdmin ? '管理员可以进入后台、管理用户和查看调用日志。' : '设为成员后该用户将无法进入后台。',
      async () => {
        await api(`/admin/api/users/${id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ role: toAdmin ? 'admin' : 'member' }),
        });
        toast('角色已更新');
        await loadUsers();
      },
    );
  } else if (button.dataset.action === 'reset') {
    state.resetTarget = id;
    $('reset-hint').textContent = `为 ${button.dataset.name} 设置新密码；重置后该用户所有会话立即失效。`;
    $('reset-password').value = '';
    openModal('modal-reset');
    $('reset-password').focus();
  }
}

async function confirmReset() {
  if (!state.resetTarget) return;
  try {
    await api(`/admin/api/users/${state.resetTarget}/reset-password`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: $('reset-password').value }),
    });
    closeModal('modal-reset');
    toast('密码已重置，请通知用户重新登录');
  } catch (error) {
    toast(error.message, 'err');
  }
}

/* ---------------- 日志 ---------------- */

function statusClass(status) {
  if (status >= 500) return 's5';
  if (status >= 400) return 's4';
  if (status >= 300) return 's3';
  return 's2';
}

function logParams() {
  const params = new URLSearchParams();
  const minutes = $('log-minutes').value;
  const method = $('log-method').value;
  const status = $('log-status').value;
  const user = $('log-user').value.trim();
  const path = $('log-path').value.trim();
  if (minutes) params.set('minutes', minutes);
  if (method) params.set('method', method);
  if (status) params.set('status', status);
  if (user) params.set('user', user);
  if (path) params.set('path', path);
  return params;
}

async function loadLogs() {
  const data = await api('/admin/api/logs?' + logParams().toString());
  state.logs = data.items;
  $('log-total').textContent = data.stats.total;
  $('log-errors').textContent = data.stats.errors;
  $('log-avg').textContent = data.stats.averageMs;
  $('log-rate').textContent = data.stats.total
    ? Math.round((data.stats.errors / data.stats.total) * 100) + '%'
    : '0%';
  $('log-empty').hidden = data.items.length > 0;
  $('log-rows').innerHTML = data.items.map((item, index) => `
    <tr data-index="${index}" style="cursor:pointer">
      <td class="nowrap mono" style="font-size:12px;color:var(--muted)">${esc(item.time.slice(0, 19).replace('T', ' '))}</td>
      <td><span class="method ${esc(item.method)}">${esc(item.method)}</span></td>
      <td class="mono" style="font-size:12px;max-width:420px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"
          title="${esc(item.path)}">${esc(item.path)}</td>
      <td><span class="pill ${statusClass(item.status)}">${item.status}</span></td>
      <td class="right tnum" style="font-size:12px">${item.duration_ms} ms</td>
      <td style="font-size:12px">${esc(item.username)}</td>
    </tr>`).join('');
}

function openDrawer(item) {
  $('drawer-body').innerHTML = `
    <dl>
      <div class="row"><dt>时间</dt><dd class="mono">${esc(item.time.replace('T', ' ').slice(0, 23))}</dd></div>
      <div class="row"><dt>方法</dt><dd><span class="method ${esc(item.method)}">${esc(item.method)}</span></dd></div>
      <div class="row"><dt>路径</dt><dd class="mono">${esc(item.path)}</dd></div>
      <div class="row"><dt>查询参数</dt><dd class="mono">${esc(item.query || '—')}</dd></div>
      <div class="row"><dt>状态</dt><dd><span class="pill ${statusClass(item.status)}">${item.status}</span></dd></div>
      <div class="row"><dt>耗时</dt><dd class="tnum">${item.duration_ms} ms</dd></div>
      <div class="row"><dt>用户</dt><dd>${esc(item.username)}</dd></div>
      <div class="row"><dt>IP</dt><dd class="mono">${esc(item.ip || '—')}</dd></div>
      <div class="row"><dt>User-Agent</dt><dd style="font-size:11px;color:var(--muted)">${esc(item.user_agent || '—')}</dd></div>
    </dl>`;
  $('drawer').classList.add('open');
  $('overlay').classList.add('open');
}

function closeDrawer() {
  $('drawer').classList.remove('open');
  $('overlay').classList.remove('open');
}

function startLive() {
  if (state.timer) clearInterval(state.timer);
  state.timer = setInterval(() => loadLogs().catch(() => {}), state.liveInterval * 1000);
}

function toggleLive() {
  state.live = $('live-toggle').checked;
  if (state.timer) { clearInterval(state.timer); state.timer = null; }
  if (state.live && state.tab === 'logs') startLive();
}

/* ---------------- 接口调试 ---------------- */

function readHistory() {
  try { return JSON.parse(localStorage.getItem('ws-admin-history') || '[]'); } catch { return []; }
}

function loadHistory() {
  const history = readHistory();
  $('call-history').innerHTML = history.map((item, index) => `
    <button data-index="${index}" title="${esc(item.method)} ${esc(item.path)}">
      ${esc(item.method)} ${esc(item.path)}
    </button>`).join('');
}

function pushHistory(entry) {
  const history = [entry, ...readHistory().filter(
    (item) => !(item.method === entry.method && item.path === entry.path)
  )].slice(0, 8);
  localStorage.setItem('ws-admin-history', JSON.stringify(history));
  loadHistory();
}

function showResponse(view) {
  state.responseView = view;
  document.querySelectorAll('#response-tabs button').forEach((button) => {
    button.classList.toggle('active', button.dataset.view === view);
  });
  $('resp-body').hidden = view !== 'body';
  $('resp-headers').hidden = view !== 'headers';
}

async function sendCall() {
  const body = $('call-body').value.trim();
  $('resp-status').className = 'pill';
  $('resp-status').textContent = '请求中…';
  $('resp-time').textContent = '';
  $('resp-size').textContent = '';
  $('resp-body').textContent = '';
  $('resp-headers').textContent = '';
  try {
    const result = await api('/admin/api/call', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        method: $('call-method').value,
        path: $('call-path').value.trim(),
        body: body || null,
      }),
    });
    state.rawResponse = result;
    $('resp-status').className = 'pill ' + statusClass(result.status);
    $('resp-status').textContent = 'HTTP ' + result.status;
    $('resp-time').textContent = result.durationMs + ' ms';
    $('resp-size').textContent = new Blob([result.body]).size + ' B';
    $('resp-body').textContent = result.body || '（空响应）';
    $('resp-headers').textContent = Object.entries(result.headers || {})
      .map(([key, value]) => `${key}: ${value}`).join('\n') || '（无响应头）';
    pushHistory({ method: $('call-method').value, path: $('call-path').value.trim(), body });
  } catch (error) {
    $('resp-status').className = 'pill s5';
    $('resp-status').textContent = '请求失败';
    $('resp-body').textContent = error.message;
    toast(error.message, 'err');
  }
}

function formatBody() {
  try {
    $('call-body').value = JSON.stringify(JSON.parse($('call-body').value), null, 2);
  } catch {
    toast('请求体不是合法 JSON', 'err');
  }
}

async function copyResponse() {
  const text = state.responseView === 'headers'
    ? $('resp-headers').textContent
    : $('resp-body').textContent;
  try {
    await navigator.clipboard.writeText(text);
    toast('已复制');
  } catch {
    toast('复制失败，请手动选择', 'err');
  }
}

/* ---------------- 初始化 ---------------- */

document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.nav button').forEach((button) => {
    button.addEventListener('click', () => switchTab(button.dataset.tab));
  });
  ['user-search', 'user-role', 'user-status'].forEach((id) => {
    $(id).addEventListener('input', renderUsers);
    $(id).addEventListener('change', renderUsers);
  });
  $('open-create-user').addEventListener('click', () => openModal('modal-user'));
  $('create-user').addEventListener('click', createUser);
  $('user-rows').addEventListener('click', onUserAction);
  $('confirm-reset').addEventListener('click', confirmReset);
  $('confirm-ok').addEventListener('click', async () => {
    const handler = state.confirmHandler;
    state.confirmHandler = null;
    closeModal('modal-confirm');
    if (handler) {
      try { await handler(); } catch (error) { toast(error.message, 'err'); }
    }
  });
  document.querySelectorAll('[data-close]').forEach((button) => {
    button.addEventListener('click', () => closeModal(button.dataset.close));
  });
  document.querySelectorAll('.modal').forEach((modal) => {
    modal.addEventListener('mousedown', (event) => {
      if (event.target === modal) modal.classList.remove('open');
    });
  });

  ['log-minutes', 'log-method', 'log-status'].forEach((id) => {
    $(id).addEventListener('change', () => loadLogs().catch(() => {}));
  });
  let logTimer = null;
  ['log-user', 'log-path'].forEach((id) => {
    $(id).addEventListener('input', () => {
      clearTimeout(logTimer);
      logTimer = setTimeout(() => loadLogs().catch(() => {}), 300);
    });
  });
  $('log-rows').addEventListener('click', (event) => {
    const row = event.target.closest('tr[data-index]');
    if (!row) return;
    const item = state.logs[Number(row.dataset.index)];
    if (item) openDrawer(item);
  });
  $('live-toggle').addEventListener('change', toggleLive);
  $('live-interval').addEventListener('change', () => {
    state.liveInterval = Number($('live-interval').value);
    if (state.live) startLive();
  });
  $('refresh-logs').addEventListener('click', () => loadLogs().catch(() => {}));
  $('close-drawer').addEventListener('click', closeDrawer);
  $('overlay').addEventListener('click', closeDrawer);

  $('send-call').addEventListener('click', sendCall);
  $('format-body').addEventListener('click', formatBody);
  $('copy-response').addEventListener('click', copyResponse);
  document.querySelectorAll('#response-tabs button').forEach((button) => {
    button.addEventListener('click', () => showResponse(button.dataset.view));
  });
  $('call-history').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-index]');
    if (!button) return;
    const item = readHistory()[Number(button.dataset.index)];
    if (!item) return;
    $('call-method').value = item.method;
    $('call-path').value = item.path;
    $('call-body').value = item.body || '';
  });

  updateThemeIcon();
  $('theme-toggle').addEventListener('click', toggleTheme);
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    if (!document.documentElement.dataset.theme) updateThemeIcon();
  });

  switchTab('users');
});
"""


def _page(username: str, display_name: str) -> str:
    initial = (display_name or username or "?")[:1].upper()
    return (
        _HTML.replace("__CSS__", _CSS)
        .replace("__SCRIPT__", _SCRIPT)
        .replace("__USERNAME__", display_name or username)
        .replace("__INITIAL__", initial)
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
