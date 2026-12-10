"""管理后台页面：用户、调用日志、接口调试。

用服务端渲染 + 原生 fetch，不引入前端构建，保持部署简单。
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.pages import resolve_user

router = APIRouter()

_CSS = """
    :root {
      color-scheme: light dark;
      --bg: #f5f5f3; --panel: #ffffff; --border: rgb(0 0 0 / 0.08);
      --text: #17171a; --muted: #6f6f78; --accent: #2563eb; --accent-2: #7c3aed;
      --danger: #dc2626; --ok: #16a34a; --code: #f4f4f5;
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --bg: #09090b; --panel: #151518; --border: rgb(255 255 255 / 0.10);
        --text: #f4f4f5; --muted: #a1a1aa; --accent: #3b82f6; --accent-2: #8b5cf6;
        --danger: #f87171; --ok: #4ade80; --code: #0f0f11;
      }
    }
    * { box-sizing: border-box; }
    body { margin: 0; background: var(--bg); color: var(--text);
      font: 14px/1.6 ui-sans-serif, system-ui, -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; }
    header { display: flex; align-items: center; gap: 12px; padding: 14px 24px;
      border-bottom: 1px solid var(--border); background: var(--panel); position: sticky; top: 0; z-index: 10; }
    header h1 { font-size: 15px; margin: 0; }
    header .spacer { flex: 1; }
    header a, header span { color: var(--muted); font-size: 13px; text-decoration: none; }
    header a:hover { color: var(--accent); }
    main { max-width: 1080px; margin: 0 auto; padding: 24px; }
    nav.tabs { display: flex; gap: 6px; margin-bottom: 18px; }
    nav.tabs button { border: 1px solid var(--border); background: var(--panel); color: var(--muted);
      padding: 7px 14px; border-radius: 9px; font-size: 13px; cursor: pointer; }
    nav.tabs button.active { color: #fff; border-color: transparent;
      background: linear-gradient(120deg, var(--accent), var(--accent-2)); }
    section.panel { display: none; }
    section.panel.active { display: block; }
    .card { background: var(--panel); border: 1px solid var(--border); border-radius: 14px; padding: 16px; margin-bottom: 16px; }
    .card h2 { margin: 0 0 12px; font-size: 14px; }
    .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    input, select, textarea { background: transparent; color: var(--text); border: 1px solid var(--border);
      border-radius: 9px; padding: 8px 10px; font: inherit; }
    input:focus, select:focus, textarea:focus { outline: none; border-color: var(--accent);
      box-shadow: 0 0 0 3px rgb(37 99 235 / 0.16); }
    textarea { width: 100%; min-height: 150px; font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
    button.primary { border: 0; border-radius: 9px; padding: 8px 14px; color: #fff; cursor: pointer;
      background: linear-gradient(120deg, var(--accent), var(--accent-2)); font-size: 13px; font-weight: 600; }
    button.ghost { border: 1px solid var(--border); background: transparent; color: var(--muted);
      border-radius: 8px; padding: 5px 10px; font-size: 12px; cursor: pointer; }
    button.ghost:hover { color: var(--text); }
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); white-space: nowrap; }
    th { color: var(--muted); font-weight: 500; font-size: 12px; }
    td.path { font-family: ui-monospace, Consolas, monospace; font-size: 12px; max-width: 420px;
      overflow: hidden; text-overflow: ellipsis; }
    .tag { display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 11px; }
    .tag.admin { background: rgb(37 99 235 / 0.12); color: var(--accent); }
    .tag.member { background: rgb(107 114 128 / 0.14); color: var(--muted); }
    .tag.off { background: rgb(220 38 38 / 0.12); color: var(--danger); }
    .stats { display: flex; gap: 18px; margin-bottom: 12px; font-size: 12px; color: var(--muted); }
    .stats b { color: var(--text); font-size: 16px; display: block; }
    pre { background: var(--code); border: 1px solid var(--border); border-radius: 10px; padding: 12px;
      font-size: 12px; overflow: auto; max-height: 420px; margin: 12px 0 0; }
    .hint { color: var(--muted); font-size: 12px; }
    .msg { margin-top: 10px; font-size: 12px; }
    .msg.error { color: var(--danger); }
    .msg.ok { color: var(--ok); }
"""

_SCRIPT = r"""
const state = { users: [], timer: null };

async function api(path, options = {}) {
  const response = await fetch(path, { credentials: 'same-origin', ...options });
  if (response.status === 401) { location.href = '/login?next=/admin'; throw new Error('未登录'); }
  const text = await response.text();
  let body = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = text; }
  if (!response.ok) {
    throw new Error(body?.error?.message || `请求失败（HTTP ${response.status}）`);
  }
  return body;
}

function el(id) { return document.getElementById(id); }
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function showMsg(text, ok = true) {
  const node = el('user-msg');
  node.textContent = text;
  node.className = 'msg ' + (ok ? 'ok' : 'error');
}

async function loadUsers() {
  state.users = await api('/admin/api/users');
  el('user-rows').innerHTML = state.users.map((user) => `
    <tr>
      <td>${esc(user.username)}</td>
      <td>${esc(user.displayName)}</td>
      <td><span class="tag ${user.role}">${user.role === 'admin' ? '管理员' : '成员'}</span></td>
      <td>${user.disabled ? '<span class="tag off">已停用</span>' : '正常'}</td>
      <td class="hint">${esc((user.lastLoginAt || '-').slice(0, 19).replace('T', ' '))}</td>
      <td>
        <button class="ghost" data-action="toggle" data-id="${user.id}" data-disabled="${user.disabled}">
          ${user.disabled ? '启用' : '停用'}
        </button>
        <button class="ghost" data-action="reset" data-id="${user.id}" data-name="${esc(user.username)}">重置密码</button>
        <button class="ghost" data-action="role" data-id="${user.id}" data-role="${user.role}">
          ${user.role === 'admin' ? '设为成员' : '设为管理员'}
        </button>
      </td>
    </tr>`).join('');
}

async function createUser() {
  const payload = {
    username: el('new-username').value.trim(),
    password: el('new-password').value,
    displayName: el('new-display').value.trim(),
    role: el('new-role').value,
  };
  try {
    await api('/admin/api/users', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    showMsg('用户已创建');
    el('new-username').value = '';
    el('new-password').value = '';
    el('new-display').value = '';
    await loadUsers();
  } catch (error) { showMsg(error.message, false); }
}

async function onUserAction(event) {
  const button = event.target.closest('button[data-action]');
  if (!button) return;
  const id = button.dataset.id;
  try {
    if (button.dataset.action === 'toggle') {
      await api(`/admin/api/users/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ disabled: button.dataset.disabled !== 'true' }),
      });
      showMsg('状态已更新');
    } else if (button.dataset.action === 'role') {
      await api(`/admin/api/users/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role: button.dataset.role === 'admin' ? 'member' : 'admin' }),
      });
      showMsg('角色已更新');
    } else if (button.dataset.action === 'reset') {
      const password = prompt(`为 ${button.dataset.name} 设置新密码（至少 10 位，含字母和数字）`);
      if (!password) return;
      await api(`/admin/api/users/${id}/reset-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
      });
      showMsg('密码已重置，该用户需要重新登录');
    }
    await loadUsers();
  } catch (error) { showMsg(error.message, false); }
}

async function loadLogs() {
  const params = new URLSearchParams();
  const user = el('log-user').value.trim();
  const path = el('log-path').value.trim();
  if (user) params.set('user', user);
  if (path) params.set('path', path);
  const data = await api('/admin/api/logs?' + params.toString());
  el('stat-total').textContent = data.stats.total;
  el('stat-errors').textContent = data.stats.errors;
  el('stat-avg').textContent = data.stats.averageMs + ' ms';
  el('log-rows').innerHTML = data.items.map((item) => `
    <tr>
      <td class="hint">${esc(item.time.slice(11, 19))}</td>
      <td>${esc(item.username)}</td>
      <td>${esc(item.method)}</td>
      <td class="path" title="${esc(item.path)}">${esc(item.path)}</td>
      <td>${item.status}</td>
      <td>${item.duration_ms} ms</td>
    </tr>`).join('');
}

async function sendCall() {
  const body = el('call-body').value.trim();
  el('call-result').textContent = '请求中…';
  try {
    const result = await api('/admin/api/call', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        method: el('call-method').value,
        path: el('call-path').value.trim(),
        body: body || null,
      }),
    });
    el('call-result').textContent =
      `HTTP ${result.status} · ${result.durationMs} ms\n\n${result.body}`;
  } catch (error) {
    el('call-result').textContent = '请求失败：' + error.message;
  }
}

function switchTab(name) {
  document.querySelectorAll('nav.tabs button').forEach((button) => {
    button.classList.toggle('active', button.dataset.tab === name);
  });
  document.querySelectorAll('section.panel').forEach((panel) => {
    panel.classList.toggle('active', panel.dataset.panel === name);
  });
  if (name === 'logs') loadLogs().catch(() => {});
  if (name === 'users') loadUsers().catch(() => {});
  if (state.timer) { clearInterval(state.timer); state.timer = null; }
  if (name === 'logs') state.timer = setInterval(() => loadLogs().catch(() => {}), 5000);
}

document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('nav.tabs button').forEach((button) => {
    button.addEventListener('click', () => switchTab(button.dataset.tab));
  });
  el('create-user').addEventListener('click', createUser);
  el('user-rows').addEventListener('click', onUserAction);
  el('refresh-logs').addEventListener('click', () => loadLogs().catch(() => {}));
  el('send-call').addEventListener('click', sendCall);
  switchTab('users');
});
"""


def _page(username: str) -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>管理后台 · 个人工作台</title>
  <style>{_CSS}</style>
</head>
<body>
  <header>
    <h1>管理后台</h1>
    <span class="spacer"></span>
    <span>{username}</span>
    <a href="/workspace">返回工作台</a>
    <a href="/logout">退出</a>
  </header>

  <main>
    <nav class="tabs">
      <button data-tab="users" class="active">用户</button>
      <button data-tab="logs">调用日志</button>
      <button data-tab="call">接口调试</button>
    </nav>

    <section class="panel active" data-panel="users">
      <div class="card">
        <h2>新建用户</h2>
        <div class="row">
          <input id="new-username" placeholder="用户名（3-32 位）" />
          <input id="new-display" placeholder="显示名称（可选）" />
          <input id="new-password" type="password" placeholder="密码（≥10 位，含字母数字）" />
          <select id="new-role">
            <option value="member">成员</option>
            <option value="admin">管理员</option>
          </select>
          <button class="primary" id="create-user">创建</button>
        </div>
        <div class="msg" id="user-msg"></div>
      </div>

      <div class="card">
        <h2>用户列表</h2>
        <table>
          <thead>
            <tr><th>用户名</th><th>显示名称</th><th>角色</th><th>状态</th><th>最近登录</th><th>操作</th></tr>
          </thead>
          <tbody id="user-rows"></tbody>
        </table>
      </div>
    </section>

    <section class="panel" data-panel="logs">
      <div class="card">
        <h2>调用情况</h2>
        <div class="stats">
          <span><b id="stat-total">0</b>请求</span>
          <span><b id="stat-errors">0</b>错误</span>
          <span><b id="stat-avg">0 ms</b>平均耗时</span>
        </div>
        <div class="row">
          <input id="log-user" placeholder="按用户筛选" />
          <input id="log-path" placeholder="按路径筛选" />
          <button class="ghost" id="refresh-logs">刷新</button>
          <span class="hint">每 5 秒自动刷新，仅保留最近 1000 条</span>
        </div>
      </div>
      <div class="card">
        <table>
          <thead><tr><th>时间</th><th>用户</th><th>方法</th><th>路径</th><th>状态</th><th>耗时</th></tr></thead>
          <tbody id="log-rows"></tbody>
        </table>
      </div>
    </section>

    <section class="panel" data-panel="call">
      <div class="card">
        <h2>接口调试</h2>
        <p class="hint">只允许调用工作台自身接口（/apis/api.workspace.halo.run/v1alpha1/ 与 /workspace/api/），以当前管理员身份执行。</p>
        <div class="row">
          <select id="call-method">
            <option>GET</option><option>POST</option><option>PUT</option><option>PATCH</option><option>DELETE</option>
          </select>
          <input id="call-path" style="flex:1;min-width:320px"
                 value="/apis/api.workspace.halo.run/v1alpha1/projects" />
          <button class="primary" id="send-call">发送</button>
        </div>
        <textarea id="call-body" placeholder='请求体（JSON），GET 可留空。例如 {{"title":"新项目"}}'></textarea>
        <pre id="call-result">等待请求…</pre>
      </div>
    </section>
  </main>

  <script>{_SCRIPT}</script>
</body>
</html>"""


@router.get("/admin", response_class=HTMLResponse, include_in_schema=False)
async def admin(request: Request, user=Depends(resolve_user)):
    if user is None:
        return RedirectResponse("/login?next=/admin", status_code=302)
    if user.role != "admin":
        return HTMLResponse(
            "<h1>403</h1><p>需要管理员权限。</p><p><a href='/workspace'>返回工作台</a></p>",
            status_code=403,
        )
    return HTMLResponse(_page(user.display_name or user.username))
