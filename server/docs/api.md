# 接口

## 约定

- 业务前缀：`/apis/api.workspace.halo.run/v1alpha1`
- 页面接口前缀：`/workspace/api`（跟随登录 Cookie，长请求走这里）
- 认证：`Authorization: Bearer <pat_令牌>` 或登录 Cookie；未登录返回 401
- 字段：请求和响应都是 camelCase；内部代码 snake_case
- 删除：统一要求 `?confirm=true`，否则 400「删除操作需要 confirm=true 二次确认」
- 错误体固定：

```json
{ "error": { "code": "BAD_REQUEST", "message": "具体原因" } }
```

常见 code：`UNAUTHORIZED`、`BAD_CREDENTIALS`、`TOO_MANY_ATTEMPTS`、`NOT_FOUND`、`CONFLICT`、`BAD_REQUEST`、`PAYLOAD_TOO_LARGE`、`AI_UNAVAILABLE`、`AI_TIMEOUT`、`AI_ERROR`。

## 认证

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/register` | `{username,password,displayName?}`，成功即登录 |
| POST | `/auth/login` | `{username,password}`，写会话 Cookie |
| POST | `/auth/logout` | 删除当前会话，204 |
| GET | `/auth/me` | 当前用户；兼容令牌返回 `legacy: true` |
| PATCH | `/auth/profile` | `{displayName}`，修改显示名称 |
| POST | `/auth/password` | `{oldPassword,newPassword}`，吊销其他会话 |
| GET | `/auth/tokens` | 个人 API 令牌列表 |
| POST | `/auth/tokens` | `{name}`，返回 `token`（只显示一次） |
| DELETE | `/auth/tokens/{id}` | 吊销令牌 |

## 项目 `/projects`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/projects` | 全部项目，按创建时间升序 |
| POST | `/projects` | 请求体见下 |
| PUT | `/projects/{name}` | 整体更新 |
| PUT | `/projects/{name}/modules/rename` | `{from,to}`，同步迁移待办标签 |
| DELETE | `/projects/{name}?confirm=true` | 有未删除待办时 409 |
| GET | `/projects/{name}/agents` | 项目 AGENTS.md |
| PUT | `/projects/{name}/agents` | `{content}`，直接覆盖 |

```json
// POST /projects
{
  "title": "培训系统",
  "modules": ["考试", "课程"],
  "status": "DEV",
  "note": "Q4 上线",
  "links": ["https://example.com"],
  "tags": ["重点"]
}
```

`status` 取值：`NOT_STARTED`、`DEV`、`TEST`、`RELEASED`、`MAINTENANCE`、`ARCHIVED`；`ACCEPTED` 兼容为 `ARCHIVED`。
传 `statusHistory` 时，最后一项状态必须等于 `status`，日期按顺序、相邻不重复。

## 待办 `/todos`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/todos` | `q`、`status`（ALL/OPEN/DONE/DISMISSED）、`priority`、`page`、`size` |
| GET | `/todos/{name}` | 单条 |
| POST | `/todos` | 创建 |
| PUT | `/todos/{name}` | 整体更新；完成/取消完成会触发重复任务 |
| DELETE | `/todos/{name}?confirm=true` | 同时从文档的 todos 列表中移除引用 |

```json
// POST /todos
{
  "title": "完成考试详情页",
  "detail": "支持导出",
  "priority": "HIGH",
  "project": "<项目 name>",
  "module": "考试",
  "reporter": "张三",
  "dueDate": "2026-12-15",
  "recurrence": "NONE"
}
```

规则：`completed` 与 `dismissed` 互斥；重复任务必须有截止日期；`AGENT` 来源只能在创建时标记为已完成。

## 文档 `/notes`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/notes?keyword=` | 摘要列表（220 字摘录） |
| GET | `/notes/{name}` | 正文 |
| POST | `/notes?linkPost=` | 新建；带文章标识时按文章去重 |
| PUT | `/notes/{name}?linkPost=` | 更新；带文章标识时同时关联 |
| POST | `/notes/ai-edit` | `{title?,content,instruction}` → `{content}` |
| DELETE | `/notes/{name}?confirm=true` | 删除 |

`linkPost` 必须是 `[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?`，否则 400「文章标识无效」。

## 快捷命令 `/commands`

`GET` 列表、`GET /{name}`、`POST`、`PUT /{name}`、`DELETE /{name}?confirm=true`。
项目字段非空时必须指向自己的项目，否则 404。

## Skill `/skills`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/skills?keyword=&project=` | 摘要列表 |
| POST | `/skills?overwrite=true` | multipart `file`，zip ≤10MB |
| GET | `/skills/{name}` | 详情（含文件内容） |
| PUT | `/skills/{name}` | 更新元信息与正文 |
| PUT | `/skills/{name}/projects` | `{projects:[...]}` |
| DELETE | `/skills/{name}?confirm=true` | 删除 |
| GET | `/skills/{name}/download` | 导出 zip |
| GET | `/skills/{name}/file?path=` | 单个文件 |

zip 规则：去掉共同外层目录后找 `SKILL.md`（大小写不敏感）；根目录单个视为一个 Skill，否则按目录拆分。同名 slug 默认跳过，`overwrite=true` 时覆盖。

## 搜索 `/search`

```
GET /search?q=培训
```

```json
{
  "q": "培训",
  "hits": [
    { "type": "todo", "name": "...", "title": "完成考试详情页", "meta": "培训系统 / 考试" }
  ]
}
```

每类（todo/project/command/note）最多 8 条，顺序固定；`q` 最长 100 字。

## 变更同步 `/changes`

```
GET /changes?since=0&limit=200
```

```json
{
  "cursor": 1765378000000,
  "oldestSeq": 1765377000000,
  "hasMore": false,
  "changes": [
    { "seq": 1765378000000, "kind": "todo", "name": "...", "deleted": false,
      "updatedAt": "2026-12-10T06:00:00Z", "payload": { "title": "..." } }
  ]
}
```

只记录待办、项目、文档；`deleted=true` 时 payload 为 null。

## 备份 `/backup`

- `GET /backup` → zip（`manifest.json` + `data.ndjson` + `attachments/`）
- `POST /backup?replace=true` → multipart `file`，返回六类计数；`replace=true` 先清空当前用户数据

## 图片 `/images`

`POST /images`，multipart `file`，仅图片、≤8MB，返回 `{"url": "/uploads/<uuid>.<ext>"}`。

## 页面接口 `/workspace/api`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET/PUT | `/settings` | 22 个设置字段，默认值见 `services/settings.py` |
| GET | `/report-defaults` | 内置报告要求与三种模板 |
| POST | `/ai-test` | `{baseUrl,model,apiKey}` → `{ok,model,latencyMs,reply}` |
| GET/PUT | `/note-templates` | `templates` 为 null 表示从未保存 |
| POST | `/note-summary` | `{title?,content,note?}` → `{summary}` |
| POST | `/ai-import` | `{text,project?}` → `{rows:[...]}` |
| POST | `/report`、`/report-v2`…`/report-v6` | `{view,start,end}` → `{title,content,todo}` |

## 管理后台 `/admin/api`（仅管理员）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/admin/api/users` | 用户列表 |
| POST | `/admin/api/users` | `{username,password,displayName?,role?}` 创建 |
| PATCH | `/admin/api/users/{id}` | 改显示名称、角色、停用；不能停用或降级自己 |
| POST | `/admin/api/users/{id}/reset-password` | `{password}`，同时吊销该用户会话 |
| GET | `/admin/api/stats` | 用户数/管理员数/停用数 + 请求量、错误数、平均耗时 |
| GET | `/admin/api/logs?limit=&user=&path=&status=&method=&minutes=` | 最近调用记录与统计 |
| POST | `/admin/api/call` | `{method,path,body?}`，以当前管理员身份执行自身接口 |

`/admin/api/call` 只允许 `/apis/api.workspace.halo.run/v1alpha1/` 和 `/workspace/api/` 前缀，防止被当成任意 HTTP 代理。

页面：`GET /admin`，非管理员 403，未登录跳登录页。
页面布局：左侧栏（用户 / 日志 / 调试）+ 顶栏 + 统计卡片；用户操作走行尾菜单与弹窗，日志点击行打开右侧详情抽屉。

## 文章代理

`/apis/api.console.halo.run/**` 与 `/apis/content.halo.run/**` 原样转发到 `HALO_BASE_URL`，由服务端附管理员令牌。未配置时返回 503「未配置博客地址，文章功能不可用」。

## 页面

| 路径 | 说明 |
|---|---|
| `/login`、`/register` | 登录/注册表单 |
| `/workspace` | 工作台外壳，注入用户名和快捷键 |
| `/logout` | 清会话并回登录页 |
| `/healthz` | 健康检查 |
| `/docs` | OpenAPI 交互文档（FastAPI 自带） |
