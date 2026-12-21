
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
  endpoints: [],
  endpointsLoaded: false,
  selectedEndpoint: null,
  endpointParams: {},
  collapsedGroups: {},
  drawerItem: null,
  auditItems: [],
  system: null,
  systemSettings: null,
  systemUptimeBase: 0,
  systemLoadedAt: 0,
  systemTicker: null,
  systemRefresher: null,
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
  $('panel-audit').hidden = tab !== 'audit';
  $('panel-system').hidden = tab !== 'system';
  const titles = {
    users: ['用户管理', '账号、角色、会话与令牌状态'],
    logs: ['调用日志', '接口请求记录与错误排查'],
    call: ['接口调试', '以当前管理员身份调用本站接口'],
    audit: ['操作审计', '管理员操作与登录失败记录'],
    system: ['系统状态', '运行状态、调度与注册开关'],
  };
  $('page-title').textContent = titles[tab][0];
  $('page-sub').textContent = titles[tab][1];
  if (tab === 'users') loadUsers().catch(() => {});
  if (tab === 'logs') loadLogs().catch(() => {});
  if (tab === 'call') { loadHistory(); ensureEndpoints(); }
  if (tab === 'audit') loadAudit().catch((error) => toast(error.message, 'err'));
  if (tab === 'system') {
    loadSystemStatus().catch((error) => toast(error.message, 'err'));
    startSystemTimers();
  } else {
    stopSystemTimers();
  }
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
          <div><b>${esc(user.username)}</b><small>${esc(user.displayName)} · ${user.sessionCount} 会话 · ${user.apiTokenCount} 令牌</small></div>
        </div>
      </td>
      <td><span class="badge ${user.role}">${user.role === 'admin' ? '管理员' : '成员'}</span></td>
      <td><span class="badge ${user.disabled ? 'off' : 'on'}">${user.disabled ? '已停用' : '正常'}</span></td>
      <td class="nowrap mono" style="font-size:12px;color:var(--muted)">${esc((user.lastActiveAt || user.lastLoginAt || '-').slice(0, 19).replace('T', ' '))}</td>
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
            <button data-action="force-logout" data-id="${user.id}" data-name="${esc(user.username)}">强制下线</button>
            <button data-action="revoke-tokens" data-id="${user.id}" data-name="${esc(user.username)}" data-tokens="${user.apiTokenCount}">
              吊销 API 令牌
            </button>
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
  } else if (button.dataset.action === 'force-logout') {
    askConfirm(
      '强制下线',
      `将立即注销 ${button.dataset.name} 的全部登录会话，不会停用账号或吊销 API 令牌。`,
      async () => {
        await api(`/admin/api/users/${id}/force-logout`, { method: 'POST' });
        toast('已强制下线');
        await loadUsers();
      },
      '强制下线',
    );
  } else if (button.dataset.action === 'revoke-tokens') {
    askConfirm(
      '吊销 API 令牌',
      `将吊销 ${button.dataset.name} 的全部 API 令牌（当前 ${button.dataset.tokens || '0'} 个），使用这些令牌的客户端会立即失效。`,
      async () => {
        const result = await api(`/admin/api/users/${id}/revoke-tokens`, { method: 'POST' });
        toast(`已吊销 ${result.revoked} 个令牌`);
        await loadUsers();
      },
      '吊销令牌',
    );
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
  const slow = $('log-slow').value;
  const user = $('log-user').value.trim();
  const path = $('log-path').value.trim();
  if (minutes) params.set('minutes', minutes);
  if (method) params.set('method', method);
  if (status) params.set('status', status);
  if (slow) params.set('minDurationMs', slow);
  if (user) params.set('user', user);
  if (path) params.set('path', path);
  return params;
}

function exportLogs(format) {
  const params = logParams();
  params.set('format', format);
  window.location.href = '/admin/api/logs/export?' + params.toString();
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
  state.drawerItem = item;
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
  state.drawerItem = null;
  $('drawer').classList.remove('open');
  $('overlay').classList.remove('open');
}

function shellQuote(value) {
  return `'${String(value).replace(/'/g, `'\\''`)}'`;
}

function buildCurl(item) {
  const url = window.location.origin + item.path + (item.query ? `?${item.query}` : '');
  const lines = [`curl -X ${item.method} ${shellQuote(url)}`];
  lines.push(`  -H ${shellQuote('Authorization: Bearer <你的 API 令牌>')}`);
  if (['POST', 'PUT', 'PATCH'].includes(item.method)) {
    lines.push(`  -H ${shellQuote('Content-Type: application/json')}`);
    lines.push(`  -d ${shellQuote('<请求体 JSON>')}`);
  }
  return lines.join(' \\' + '\n');
}

async function copyCurl() {
  const item = state.drawerItem;
  if (!item) return;
  try {
    await navigator.clipboard.writeText(buildCurl(item));
    const needsBody = ['POST', 'PUT', 'PATCH'].includes(item.method);
    toast(needsBody ? '已复制 curl，请求体需按实际补充' : '已复制 curl');
  } catch {
    toast('复制失败，请手动选择', 'err');
  }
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

const API_PREFIX = '/api/v1';

function shortPath(path) {
  return path.startsWith(API_PREFIX) ? (path.slice(API_PREFIX.length) || '/') : path;
}

function ensureEndpoints() {
  if (state.endpointsLoaded) return;
  loadEndpoints();
}

async function loadEndpoints() {
  try {
    const data = await api('/admin/api/endpoints');
    state.endpoints = data.groups || [];
    state.endpointsLoaded = true;
    const total = state.endpoints.reduce((sum, group) => sum + group.items.length, 0);
    $('endpoint-count').textContent = total ? total + ' 个接口' : '';
    renderEndpoints();
  } catch (error) {
    $('endpoint-list').innerHTML = `<div class="empty">${esc(error.message)}</div>`;
  }
}

function findEndpoint(method, path) {
  for (const group of state.endpoints) {
    const found = group.items.find((item) => item.method === method && item.path === path);
    if (found) return found;
  }
  return null;
}

function renderEndpoints() {
  const keyword = $('endpoint-search').value.trim().toLowerCase();
  const groups = state.endpoints.map((group) => ({
    ...group,
    items: group.items.filter((item) => {
      if (!keyword) return true;
      return [group.label, item.label, item.method, item.path, shortPath(item.path)]
        .some((text) => text.toLowerCase().includes(keyword));
    }),
  })).filter((group) => group.items.length);
  if (!groups.length) {
    $('endpoint-list').innerHTML = `<div class="empty">${state.endpoints.length ? '没有匹配的接口' : '暂无可用接口'}</div>`;
    return;
  }
  const selected = state.selectedEndpoint;
  $('endpoint-list').innerHTML = groups.map((group) => {
    const collapsed = !!state.collapsedGroups[group.key];
    return `
      <div class="endpoint-group${collapsed ? ' collapsed' : ''}" data-group="${esc(group.key)}">
        <button type="button" class="endpoint-group-head" aria-expanded="${collapsed ? 'false' : 'true'}">
          <svg viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>
          <span>${esc(group.label)}</span>
          <span class="group-count tnum">${group.items.length}</span>
        </button>
        <div class="endpoint-items">
          ${group.items.map((item) => {
            const active = selected && selected.method === item.method && selected.path === item.path;
            return `
              <button type="button" class="endpoint-item${active ? ' active' : ''}"
                      data-method="${esc(item.method)}" data-path="${esc(item.path)}"
                      title="${esc(item.method)} ${esc(item.path)}">
                <span class="method">${esc(item.method)}</span>
                <span class="endpoint-text">
                  <b>${esc(item.label)}</b>
                  <small class="mono">${esc(shortPath(item.path))}</small>
                </span>
              </button>`;
          }).join('')}
        </div>
      </div>`;
  }).join('');
}

function refreshCallPreview() {
  const endpoint = state.selectedEndpoint;
  if (!endpoint) return;
  let path = endpoint.path;
  (endpoint.pathParams || []).forEach((param) => {
    const value = (state.endpointParams[param] || '').trim();
    path = path.split(`{${param}}`).join(value ? encodeURIComponent(value) : `{${param}}`);
  });
  const query = $('call-query').value.trim().replace(/^[?&]+/, '');
  $('call-path-preview').textContent = query ? `${path}?${query}` : path;
}

function renderPathParams(endpoint) {
  const container = $('call-path-params');
  const params = endpoint.pathParams || [];
  if (!params.length) {
    container.hidden = true;
    container.innerHTML = '';
    return;
  }
  container.hidden = false;
  container.innerHTML = params.map((param) => `
    <label>${esc(param)}
      <input data-param="${esc(param)}" value="${esc(state.endpointParams[param] || '')}" placeholder="填写 ${esc(param)}" />
    </label>`).join('');
}

function renderUploadFields(endpoint) {
  const container = $('call-upload');
  if (endpoint.bodyKind !== 'multipart') {
    container.hidden = true;
    container.innerHTML = '';
    return;
  }
  const fields = (endpoint.fileFields && endpoint.fileFields.length) ? endpoint.fileFields : ['file'];
  container.hidden = false;
  container.innerHTML = `<div class="upload-hint">该接口使用 multipart/form-data，请选择要上传的文件</div>`
    + fields.map((field) => `
      <label>${esc(field)}
        <input type="file" data-file-field="${esc(field)}" />
      </label>`).join('');
}

function selectEndpoint(endpoint) {
  state.selectedEndpoint = endpoint;
  state.endpointParams = {};
  $('call-selected-label').textContent = endpoint.label;
  $('call-method-badge').textContent = endpoint.method;
  $('call-query').value = endpoint.suggestedQuery || '';
  $('call-body').value = endpoint.bodyTemplate || '';
  $('call-fields').hidden = false;
  const isJson = endpoint.bodyKind === 'json';
  $('call-body-wrap').hidden = !isJson;
  $('format-body').hidden = !isJson;
  $('call-body').placeholder = isJson ? '请求体（JSON）' : '';
  renderUploadFields(endpoint);
  const queryParams = endpoint.queryParams || [];
  if (queryParams.length) {
    $('call-query-hints').hidden = false;
    $('call-query-hints').textContent = '可用参数：' + queryParams.map((param) => {
      const hasDefault = param.default !== null && param.default !== undefined && param.default !== '';
      const suffix = hasDefault ? `（默认 ${param.default}）` : (param.required ? '（必填）' : '');
      return param.name + suffix;
    }).join('、');
  } else {
    $('call-query-hints').hidden = true;
    $('call-query-hints').textContent = '';
  }
  $('send-call').disabled = false;
  renderPathParams(endpoint);
  refreshCallPreview();
  renderEndpoints();
}

function readHistory() {
  try { return JSON.parse(localStorage.getItem('ws-admin-history') || '[]'); } catch { return []; }
}

function loadHistory() {
  const history = readHistory();
  $('call-history').innerHTML = history.map((item, index) => `
    <button data-index="${index}" title="${esc(item.method)} ${esc(item.path)}">
      ${esc(item.method)} ${esc(item.endpointLabel || item.path)}
    </button>`).join('');
}

function pushHistory(entry) {
  const history = [entry, ...readHistory().filter(
    (item) => !(item.method === entry.method && item.path === entry.path)
  )].slice(0, 8);
  localStorage.setItem('ws-admin-history', JSON.stringify(history));
  loadHistory();
}

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function matchEndpointForHistory(entry) {
  if (entry.endpoint) {
    const exact = findEndpoint(entry.method, entry.endpoint);
    if (exact) return exact;
  }
  const purePath = entry.path.split('?')[0];
  for (const group of state.endpoints) {
    for (const item of group.items) {
      if (item.method !== entry.method) continue;
      const pattern = '^' + item.path.split(/\{[^}]+\}/).map(escapeRegExp).join('[^/?#]+') + '$';
      if (new RegExp(pattern).test(purePath)) return item;
    }
  }
  return null;
}

function extractPathParams(template, actualPath) {
  const names = [...template.matchAll(/\{([^}]+)\}/g)].map((match) => match[1]);
  if (!names.length) return {};
  const pattern = '^' + template.split(/\{[^}]+\}/).map(escapeRegExp).join('([^/?#]+)') + '$';
  const matched = new RegExp(pattern).exec(actualPath);
  if (!matched) return {};
  const values = {};
  names.forEach((name, index) => {
    values[name] = decodeURIComponent(matched[index + 1] || '');
  });
  return values;
}

function restoreHistory(entry) {
  const endpoint = matchEndpointForHistory(entry);
  if (!endpoint) {
    toast('历史记录中的接口已不在列表里', 'err');
    return;
  }
  const purePath = entry.path.split('?')[0];
  const queryFromPath = entry.path.includes('?') ? entry.path.slice(entry.path.indexOf('?') + 1) : '';
  selectEndpoint(endpoint);
  state.endpointParams = entry.params
    ? { ...entry.params }
    : extractPathParams(endpoint.path, purePath);
  renderPathParams(endpoint);
  $('call-query').value = entry.query !== undefined ? entry.query : queryFromPath;
  $('call-body').value = entry.body !== undefined ? entry.body : (endpoint.bodyTemplate || '');
  refreshCallPreview();
}

function showResponse(view) {
  state.responseView = view;
  document.querySelectorAll('#response-tabs button').forEach((button) => {
    button.classList.toggle('active', button.dataset.view === view);
  });
  $('resp-body').hidden = view !== 'body';
  $('resp-headers').hidden = view !== 'headers';
}

function readFileBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
    reader.onerror = () => reject(new Error('读取文件失败'));
    reader.readAsDataURL(file);
  });
}

async function collectUploadFiles() {
  const inputs = [...document.querySelectorAll('#call-upload input[type="file"]')];
  const files = [];
  for (const input of inputs) {
    const file = input.files && input.files[0];
    const field = input.dataset.fileField || 'file';
    if (!file) throw new Error(`请选择上传文件：${field}`);
    files.push({
      field,
      filename: file.name,
      contentBase64: await readFileBase64(file),
    });
  }
  return files;
}

async function sendCall() {
  const endpoint = state.selectedEndpoint;
  if (!endpoint) {
    toast('请先从左侧选择接口', 'err');
    return;
  }
  const missing = (endpoint.pathParams || []).filter(
    (param) => !(state.endpointParams[param] || '').trim()
  );
  if (missing.length) {
    toast(`请填写路径参数：${missing.join('、')}`, 'err');
    const input = document.querySelector(`#call-path-params input[data-param="${CSS.escape(missing[0])}"]`);
    if (input) input.focus();
    return;
  }
  const path = $('call-path-preview').textContent.trim();
  let body = '';
  let files = [];
  if (endpoint.bodyKind === 'multipart') {
    try {
      files = await collectUploadFiles();
    } catch (error) {
      toast(error.message, 'err');
      return;
    }
  } else if (endpoint.bodyKind === 'json') {
    body = $('call-body').value.trim();
  }
  const payload = { method: endpoint.method, path, body: body || null };
  if (files.length) payload.files = files;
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
      body: JSON.stringify(payload),
    });
    state.rawResponse = result;
    $('resp-status').className = 'pill ' + statusClass(result.status);
    $('resp-status').textContent = 'HTTP ' + result.status;
    $('resp-time').textContent = result.durationMs + ' ms';
    $('resp-size').textContent = new Blob([result.body]).size + ' B';
    $('resp-body').textContent = result.body || '（空响应）';
    $('resp-headers').textContent = Object.entries(result.headers || {})
      .map(([key, value]) => `${key}: ${value}`).join('\n') || '（无响应头）';
    pushHistory({
      method: endpoint.method,
      path,
      body,
      endpoint: endpoint.path,
      endpointLabel: endpoint.label,
      params: { ...state.endpointParams },
      query: $('call-query').value.trim(),
    });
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

/* ---------------- 操作审计 ---------------- */

function auditDetail(item) {
  const detail = item.detail || {};
  const roleName = (value) => (value === 'admin' ? '管理员' : '成员');
  if (item.action === 'user.create') return `角色：${roleName(detail.role)}`;
  if (item.action === 'user.role') return `${roleName(detail.from)} → ${roleName(detail.to)}`;
  if (item.action === 'user.update_profile') return `${detail.from || ''} → ${detail.to || ''}`;
  if (item.action === 'user.disable') return detail.sessionsRevoked ? '已同时注销全部会话' : '';
  if (item.action === 'user.enable') return '';
  if (item.action === 'user.reset_password') return '已同时注销全部会话';
  if (item.action === 'user.force_logout') return '注销全部登录会话';
  if (item.action === 'user.revoke_tokens') return `吊销 ${detail.revoked ?? 0} 个令牌`;
  if (item.action === 'system.registration') return detail.enabled ? '开启自助注册' : '关闭自助注册';
  if (detail.reason) return String(detail.reason);
  return '';
}

function renderAudit(data) {
  const stats = data.stats || {};
  $('audit-total').textContent = stats.total ?? 0;
  $('audit-admin').textContent = stats.adminOps ?? 0;
  $('audit-login').textContent = stats.loginFailures ?? 0;
  state.auditItems = data.items || [];
  $('audit-empty').hidden = state.auditItems.length > 0;
  $('audit-rows').innerHTML = state.auditItems.map((item) => `
    <tr>
      <td class="nowrap mono" style="font-size:12px;color:var(--muted)">${esc((item.time || '').slice(0, 19).replace('T', ' '))}</td>
      <td><span class="badge ${item.category === 'login' ? 'member' : 'admin'}">${item.category === 'login' ? '登录' : '管理'}</span></td>
      <td style="font-size:12px">${esc(item.label)}</td>
      <td style="font-size:12px">${esc(item.actor)}</td>
      <td style="font-size:12px">${esc(item.target || '—')}</td>
      <td style="font-size:12px;color:var(--muted)">${esc(auditDetail(item))}</td>
      <td class="mono" style="font-size:12px;color:var(--muted)">${esc(item.ip || '—')}</td>
    </tr>`).join('');
}

async function loadAudit() {
  const params = new URLSearchParams();
  const category = $('audit-category').value;
  const search = $('audit-search').value.trim();
  const minutes = $('audit-minutes').value;
  if (category) params.set('category', category);
  if (search) params.set('q', search);
  if (minutes) params.set('minutes', minutes);
  const data = await api('/admin/api/audit?' + params.toString());
  renderAudit(data);
}

/* ---------------- 系统状态 ---------------- */

function formatBytes(value) {
  let bytes = Number(value) || 0;
  if (bytes < 1024) return bytes + ' B';
  const units = ['KB', 'MB', 'GB', 'TB'];
  let index = -1;
  do {
    bytes /= 1024;
    index += 1;
  } while (bytes >= 1024 && index < units.length - 1);
  return bytes.toFixed(bytes >= 10 ? 0 : 1) + ' ' + units[index];
}

function formatDuration(seconds) {
  const total = Math.max(0, Math.floor(Number(seconds) || 0));
  const days = Math.floor(total / 86400);
  const hours = Math.floor((total % 86400) / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (days) return `${days}天 ${hours}小时`;
  if (hours) return `${hours}小时 ${minutes}分`;
  return `${minutes}分 ${total % 60}秒`;
}

function formatTime(value) {
  return value ? String(value).replace('T', ' ') : '—';
}

function renderUptime() {
  if (!state.systemLoadedAt) return;
  const elapsed = Math.max(0, Math.floor((Date.now() - state.systemLoadedAt) / 1000));
  $('sys-uptime').textContent = formatDuration(state.systemUptimeBase + elapsed);
}

function stopSystemTimers() {
  if (state.systemTicker) { clearInterval(state.systemTicker); state.systemTicker = null; }
  if (state.systemRefresher) { clearInterval(state.systemRefresher); state.systemRefresher = null; }
}

function startSystemTimers() {
  stopSystemTimers();
  state.systemTicker = setInterval(renderUptime, 1000);
  // 每秒只更新运行时长；数据库延迟、磁盘和调度信息每 15 秒重新取一次
  state.systemRefresher = setInterval(() => {
    if (state.tab !== 'system' || document.hidden) return;
    loadSystemStatus().catch(() => {});
  }, 15000);
}

function renderSystemStatus(data) {
  const ok = data.status === 'ok';
  $('sys-status').textContent = ok ? '正常' : '异常';
  $('sys-status').style.color = ok ? 'var(--ok)' : 'var(--err)';
  $('sys-version').textContent = '版本 ' + data.version;
  state.systemUptimeBase = Math.max(0, Number(data.uptimeSeconds) || 0);
  state.systemLoadedAt = Date.now();
  renderUptime();
  const db = data.database || {};
  $('sys-db').textContent = db.connected ? '已连接' : '连接失败';
  $('sys-db').style.color = db.connected ? 'var(--ok)' : 'var(--err)';
  $('sys-db-meta').textContent = `${db.backend || '-'} · ${db.latencyMs ?? 0} ms`
    + (db.error ? ' · 有错误' : '');
  const dataDir = data.dataDir || {};
  $('sys-data').textContent = formatBytes(dataDir.usedBytes);
  $('sys-disk-meta').textContent = `磁盘剩余 ${formatBytes(dataDir.diskFreeBytes)} / 共 ${formatBytes(dataDir.diskTotalBytes)}`;
  $('sys-data-path').textContent = '数据目录：' + (dataDir.path || '-');
  const scheduler = data.scheduler || {};
  const stateText = scheduler.enabled
    ? (scheduler.running ? '运行中' : '已启用但未运行')
    : '未启用';
  $('sys-scheduler-state').textContent = stateText;
  $('sys-next-report').textContent = formatTime(scheduler.nextReportAt);
  $('sys-next-backup').textContent = formatTime(scheduler.nextBackupAt);
  $('sys-report-users').textContent = scheduler.reportUsers ?? 0;
  $('sys-backup-users').textContent = scheduler.backupUsers ?? 0;
}

async function loadSystemStatus() {
  const [status, settings] = await Promise.all([
    api('/admin/api/status'),
    api('/admin/api/system/settings'),
  ]);
  state.system = status;
  state.systemSettings = settings;
  renderSystemStatus(status);
  $('registration-toggle').checked = !!settings.registrationEnabled;
  $('registration-env').textContent = `环境变量默认值：${settings.envDefault ? '允许注册' : '关闭注册'}`;
  refreshServiceChip();
}

async function saveRegistrationToggle(enabled) {
  try {
    const settings = await api('/admin/api/system/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ registrationEnabled: enabled }),
    });
    state.systemSettings = settings;
    if (state.system) state.system.registrationEnabled = settings.registrationEnabled;
    $('registration-toggle').checked = !!settings.registrationEnabled;
    $('registration-env').textContent = `环境变量默认值：${settings.envDefault ? '允许注册' : '关闭注册'}`;
    toast(settings.registrationEnabled ? '已开启自助注册' : '已关闭自助注册');
  } catch (error) {
    $('registration-toggle').checked = !enabled;
    toast(error.message, 'err');
  }
}

async function refreshServiceChip() {
  const dot = $('service-dot');
  const label = $('service-label');
  try {
    const response = await fetch('/healthz', { credentials: 'same-origin' });
    const body = await response.json().catch(() => ({}));
    const ok = response.ok && body.status === 'ok';
    dot.className = 'dot' + (ok ? '' : ' bad');
    label.textContent = ok ? '服务正常' : '服务异常';
  } catch {
    dot.className = 'dot bad';
    label.textContent = '服务异常';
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
  // 行尾菜单用 fixed 定位：卡片有 overflow:hidden，absolute 弹层会被裁掉
  document.addEventListener('toggle', (event) => {
    const menu = event.target;
    if (!(menu instanceof HTMLElement) || !menu.classList.contains('menu') || !menu.open) return;
    const anchor = menu.querySelector('summary');
    const pop = menu.querySelector('.menu-pop');
    if (!anchor || !pop) return;
    const rect = anchor.getBoundingClientRect();
    pop.style.top = Math.round(rect.bottom + 6) + 'px';
    pop.style.right = Math.round(window.innerWidth - rect.right) + 'px';
  }, true);
  document.addEventListener('click', (event) => {
    document.querySelectorAll('details.menu[open]').forEach((menu) => {
      if (!menu.contains(event.target)) menu.open = false;
    });
  });
  ['scroll', 'resize'].forEach((type) => {
    window.addEventListener(type, () => {
      document.querySelectorAll('details.menu[open]').forEach((menu) => { menu.open = false; });
    }, { capture: true, passive: true });
  });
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

  ['log-minutes', 'log-method', 'log-status', 'log-slow'].forEach((id) => {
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
  $('export-logs-json').addEventListener('click', () => exportLogs('json'));
  $('export-logs-csv').addEventListener('click', () => exportLogs('csv'));
  $('close-drawer').addEventListener('click', closeDrawer);
  $('overlay').addEventListener('click', closeDrawer);
  $('copy-curl').addEventListener('click', copyCurl);

  ['audit-category', 'audit-minutes'].forEach((id) => {
    $(id).addEventListener('change', () => loadAudit().catch((error) => toast(error.message, 'err')));
  });
  let auditTimer = null;
  $('audit-search').addEventListener('input', () => {
    clearTimeout(auditTimer);
    auditTimer = setTimeout(() => loadAudit().catch((error) => toast(error.message, 'err')), 300);
  });
  $('refresh-audit').addEventListener('click', () => loadAudit().catch((error) => toast(error.message, 'err')));
  $('refresh-status').addEventListener('click', () => loadSystemStatus().catch((error) => toast(error.message, 'err')));
  $('registration-toggle').addEventListener('change', (event) => {
    saveRegistrationToggle(event.target.checked);
  });

  $('send-call').addEventListener('click', sendCall);
  $('format-body').addEventListener('click', formatBody);
  $('copy-response').addEventListener('click', copyResponse);
  document.querySelectorAll('#response-tabs button').forEach((button) => {
    button.addEventListener('click', () => showResponse(button.dataset.view));
  });
  $('endpoint-search').addEventListener('input', renderEndpoints);
  $('endpoint-list').addEventListener('click', (event) => {
    const head = event.target.closest('.endpoint-group-head');
    if (head) {
      const key = head.closest('.endpoint-group').dataset.group;
      state.collapsedGroups[key] = !state.collapsedGroups[key];
      renderEndpoints();
      return;
    }
    const item = event.target.closest('.endpoint-item');
    if (!item) return;
    const endpoint = findEndpoint(item.dataset.method, item.dataset.path);
    if (endpoint) selectEndpoint(endpoint);
  });
  $('call-path-params').addEventListener('input', (event) => {
    const input = event.target.closest('input[data-param]');
    if (!input) return;
    state.endpointParams[input.dataset.param] = input.value;
    refreshCallPreview();
  });
  $('call-query').addEventListener('input', refreshCallPreview);
  $('call-history').addEventListener('click', (event) => {
    const button = event.target.closest('button[data-index]');
    if (!button) return;
    const item = readHistory()[Number(button.dataset.index)];
    if (item) restoreHistory(item);
  });

  updateThemeIcon();
  $('theme-toggle').addEventListener('click', toggleTheme);
  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    if (!document.documentElement.dataset.theme) updateThemeIcon();
  });

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) return;
    if (state.tab === 'system') loadSystemStatus().catch(() => {});
    refreshServiceChip();
  });

  refreshServiceChip();
  setInterval(refreshServiceChip, 60000);
  switchTab('users');
});
