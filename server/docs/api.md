# 接口

## 约定

- 业务 API 前缀：`/api/v1`
- 页面网关前缀：`/workspace/api`（跟随登录 Cookie，长请求走这里）
- 附件媒体地址：`/attachments/{id}`、历史 `/uploads/{name}`（不带前缀，便于笔记正文直接引用）
- 管理后台 API：`/admin/api`
- 认证：`Authorization: Bearer <pat_令牌>` 或登录 Cookie；未登录返回 401
- 字段：请求和响应都是 camelCase；内部代码 snake_case
- 交互文档：`GET /docs`（Swagger UI）与 `GET /redoc`；OpenAPI JSON 为 `GET /openapi.json`，包含应用说明、标签分组、全部接口中文摘要 / 详细说明、统一错误响应、鉴权方案与模型字段说明 / 示例
- 删除：统一要求 `?confirm=true`，否则 400「删除操作需要 confirm=true 二次确认」
- 响应头：每个响应带 `X-Request-ID`；客户端传入合法值会透传，否则服务端生成
- 错误体固定：

```json
{ "error": { "code": "BAD_REQUEST", "message": "具体原因" } }
```

常见 code：`UNAUTHORIZED`、`BAD_CREDENTIALS`、`TOO_MANY_ATTEMPTS`、`REGISTRATION_CLOSED`、`NOT_FOUND`、`CONFLICT`、`BAD_REQUEST`、`PAYLOAD_TOO_LARGE`、`BUILTIN_SKILL`、`AI_UNAVAILABLE`、`AI_TIMEOUT`、`AI_ERROR`。

## 认证 `/auth`

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/register` | `{username,password,displayName?}`，成功即写会话 Cookie |
| POST | `/auth/login` | `{username,password}`，写会话 Cookie |
| POST | `/auth/logout` | 删除当前会话并清 Cookie，204 |
| GET | `/auth/me` | 当前用户（含 `avatar`、`role`）；兼容单令牌返回 `legacy: true` |
| PATCH | `/auth/profile` | `{displayName?, avatar?}`，局部更新；`avatar` 可为空串（首字母默认）、预设 SVG data URL 或本人图片附件 `/attachments/<id>` |
| POST | `/auth/password` | `{oldPassword,newPassword}`，吊销全部会话，204 |
| GET | `/auth/tokens` | 个人 API 令牌列表 |
| POST | `/auth/tokens` | `{name?}`，返回 `token`（只显示一次） |
| DELETE | `/auth/tokens/{id}` | 吊销个人 API 令牌，204 |

## 项目 `/projects`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/projects` | 全部项目，按创建时间升序 |
| POST | `/projects` | 创建项目 |
| PUT | `/projects/{name}` | 整体更新 |
| PUT | `/projects/{name}/modules/rename` | `{from,to}`，同步迁移待办 / 文档 / 图上的模块标签 |
| DELETE | `/projects/{name}?confirm=true` | 有未删除待办时 409 |
| GET | `/projects/{name}/agents` | 项目 AGENTS.md |
| PUT | `/projects/{name}/agents` | `{content}`，直接覆盖；请求体上限 256KiB |
| GET | `/projects/{name}/git` | 项目 Git 历史 `{project,importedAt,commits}` |
| GET | `/projects/{name}/git/{hash}` | 单条提交详情 |
| PUT | `/projects/{name}/git` | 覆盖导入，`{commits:[...]}` |
| DELETE | `/projects/{name}/git?confirm=true` | 清空项目 Git 历史 |
| POST | `/projects/{name}/local-sync` | 从本地仓库同步项目资料；body `{repo?, agents?, skills?}` |
| POST | `/projects/{name}/git/sync` | 从本地仓库执行 `git log` 同步提交历史；body `{repo?}` |

```json
// POST /api/v1/projects
{
  "title": "培训系统",
  "modules": ["考试", "课程"],
  "status": "DEV",
  "note": "Q4 上线",
  "environments": [
    {
      "name": "开发环境",
      "url": "http://localhost:8080",
      "variables": [
        {"key": "token", "value": "dev-token"},
        {"key": "tenant", "value": "demo"},
        {"key": "username", "value": ""},
        {"key": "password", "value": ""}
      ],
      "auth": {
        "type": "bearer",
        "autoLogin": {
          "enabled": true,
          "loginUrl": "/api/users/login/",
          "loginBody": "{\"username\":\"{{username}}\",\"password\":\"{{password}}\"}",
          "tokenPath": "access",
          "refreshUrl": "/api/token/refresh/",
          "refreshBody": "{\"refresh\":\"{{refreshToken}}\"}",
          "refreshTokenPath": "refresh"
        }
      }
    },
    {"name": "测试环境", "url": "https://test.example.com", "variables": []},
    {"name": "生产环境", "url": "https://api.example.com", "variables": []}
  ],
  "swaggerUrl": "/swagger/?format=openapi",
  "tags": ["工作"]
}
```

`environments` 默认内置开发环境 / 测试环境 / 生产环境（新建时省略则自动补三个空 URL 项）；名称不可重复，URL 可留空，非空时需以 `http://` 或 `https://` 开头；最多 10 个。每个环境可带 `variables`（最多 50 个，`key` 非空且同环境内唯一、最长 64，`value` 最长 2000）；API 调试请求用 `{{变量名}}` 引用，`baseUrl` 自动等于当前环境 URL（可被同名变量覆盖）。

`swaggerUrl` 可空，为项目保留的 Swagger / OpenAPI 同步地址：以 `/` 开头（按所选环境 URL 拼接）、含 `{{变量}}` 模板或 `http(s)://` 完整地址，最长 2048。Swagger 导入弹窗打开时自动带入该地址；`sourceUrl` 导入成功后会用原始输入（未传时用解析后的 `sourceUrl`）回写。

每个环境还可带默认 `auth`（`none | bearer | basic | apiKey`，字段与 API 请求认证相同，凭证支持 `{{变量}}`）；`auth.autoLogin` 开启时仅支持 Bearer：`{enabled, loginUrl, loginBody, tokenPath, refreshUrl?, refreshBody?, refreshTokenPath?}`。`loginUrl` / `refreshUrl` 支持相对路径（按环境 URL 拼接）或 http/https 绝对地址；请求体为 JSON 字符串模板，可用环境变量及 `{{refreshToken}}`；`tokenPath` 默认 `access`，`refreshTokenPath` 默认 `refresh`。启用自动登录时必须填写 `loginUrl`，且环境鉴权类型必须是 `bearer`。

`status` 取值：`NOT_STARTED`、`DEV`、`TEST`、`RELEASED`、`MAINTENANCE`、`ARCHIVED`；`ACCEPTED` 兼容为 `ARCHIVED`。
传 `statusHistory` 时，最后一项状态必须等于 `status`，日期按顺序、相邻不重复。

Git 历史每条提交为 `{hash, parents, author, authoredAt, subject, refs}`，最多 2000 条；按 hash 去重并按作者时间倒序保存，`importedAt` 由服务端维护：

```json
// PUT /api/v1/projects/{name}/git
{
  "commits": [
    {
      "hash": "55660d98751e0f02952acc6ad68afccc236c836f",
      "parents": ["7f9852ef268b01b8058358c800d12f30fa11b555"],
      "author": "xiahan",
      "authoredAt": "2026-12-11T15:05:15+08:00",
      "subject": "chore: 归档 0.6.292 已上线改动",
      "refs": ["HEAD -> feat/standalone-server"]
    }
  ]
}
```

## 待办 `/todos`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/todos` | `q`、`status`（ALL/OPEN/DONE/DISMISSED）、`priority`、`page`、`size` |
| GET | `/todos/{name}` | 单条 |
| POST | `/todos` | 创建 |
| PUT | `/todos/{name}` | 整体更新；完成 / 取消完成会触发重复任务 |
| DELETE | `/todos/{name}?confirm=true` | 同时从文档的 todos 列表中移除引用 |

```json
// POST /api/v1/todos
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

规则：`completed` 与 `dismissed` 互斥；重复任务必须有截止日期；`AGENT` 来源只能在创建时标记为已完成。响应里的 `autoGenerated` 标记该条是否由重复规则自动生成。

## 文档 `/notes`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/notes?keyword=&purpose=work\|study` | 摘要列表（220 字摘录）；`purpose` 是兼容入口：`work`（默认）读 `workspace_notes`，`study` 读 `workspace_notebook_notes` |
| GET | `/notes/{name}` | 正文 |
| POST | `/notes` | 新建；body 可含 `title/content/project/module/todos/tags/purpose` 等；`purpose=study` 写入 `workspace_notebook_notes`（只保存标题/正文/摘要，忽略项目/标签/待办），否则写入 `workspace_notes` |
| PUT | `/notes/{name}` | 更新，服务端刷新 `updatedAt` |
| POST | `/notes/ai-edit` | `{title?,content,instruction,note?}` → `{content}`；带 `note` 时额外带入所属项目（标题/说明/模块）、模块、标签与关联待办（标题 + 短详情，最多 10 条）作为背景 |
| DELETE | `/notes/{name}?confirm=true` | 删除 |

## 图 `/diagrams`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/diagrams?keyword=&project=&module=&todo=&purpose=work\|study` | 摘要列表，不含 scene；`purpose=study` 读 `workspace_notebook_diagrams`，默认 `work` 读 `workspace_diagrams` |
| GET | `/diagrams/{name}` | 详情，`scene` 为 `.excalidraw` JSON 文本 |
| POST | `/diagrams` | 新建，body `{title,scene?,project?,module?,todos?,purpose?}`；`purpose=study` 写入 `workspace_notebook_diagrams`（只保存标题/场景），否则写入 `workspace_diagrams` |
| PUT | `/diagrams/{name}` | 局部更新；未出现的字段保持不变，`scene` 缺省不覆盖 |
| DELETE | `/diagrams/{name}?confirm=true` | 删除 |

规则：module 只在 project 非空时保留；todos 存待办 name，重复项会去重；scene 上限 6MB。删除待办会从图里移除引用，项目改标签名 / 删标签会同步迁移或清空图上的 module。

## 笔记 `/notebook`

笔记页只管理学习笔记与学习图；文档页 / 图页只展示应用文档与应用图。数据已分表：`workspace_notes` / `workspace_diagrams` 只存应用文档/图（已移除 `purpose` 列），学习笔记/学习图存 `workspace_notebook_notes` / `workspace_notebook_diagrams`（学习笔记字段为 name/owner/title/content/summary/created_at/updated_at，学习图字段为 name/owner/title/scene/created_at/updated_at，均不含项目/标签/待办）。`/notes`、`/diagrams` 的 `purpose` 参数与 `purpose=study` 创建请求作为兼容入口按用途读写对应表；按 `name` 查询/更新/删除自动定位所在表。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/notebook/tree` | 学习项的扁平树：`folders`（`id/title/parentId/position`）与 `items`（`kind/name/title/folderId/project/module/tags/todos/summary/excerpt/updatedAt`） |
| POST | `/notebook/folders` | 新建文件夹 `{title,parentId?}`；同父级重名 400 |
| PUT | `/notebook/folders/{id}` | 局部更新 `{title?,parentId?}`；禁止移入自身或子孙 |
| DELETE | `/notebook/folders/{id}?confirm=true` | 删除文件夹子树；其中的学习笔记/图移到被删文件夹的上一级，不删除内容 |
| PUT | `/notebook/items/{kind}/{name}` | `{folderId}` 把学习文档/图移入文件夹，`null` 回根目录；非 `study` 条目 400 |
| GET | `/notebook/export` | 导出全部学习内容 ZIP：文件夹目录（含空文件夹）、`.md`、`.excalidraw`、`__notebook_assets__/` 图片；Markdown 图片改为相对链接，图引用改为导出文件名 |
| GET | `/notebook/export/{kind}/{name}` | 单条导出：`note` 返回 `.md`（引用图片内联为 data URI），`diagram` 返回 `.excalidraw` |
| POST | `/notebook/import?folderId=` | multipart `file`，支持 `.md` / `.markdown` / `.excalidraw` / `.zip`。ZIP 还原文件夹树（忽略其他文件，但保留 Markdown 引用的图片并转存为附件，引用图改写为新导入的图）；单文件放入 `folderId` 或根目录。返回 `foldersCreated/notesImported/diagramsImported/imagesImported/ignoredFiles/warnings` |

规则：ZIP 中 Markdown 的相对图片路径按文件所在目录解析；`data:image/...;base64` 图片也会转存为附件；`__MACOSX`、隐藏文件、越界路径与无关文件忽略。单文件导入上限 100MB、图片 32MB、Markdown 200000 字。

## 快捷命令 `/commands`

`GET` 列表、`GET /{name}`、`POST`、`PUT /{name}`、`DELETE /{name}?confirm=true`。
项目字段非空时必须指向自己的项目，否则 404。

## API 调试 `/apis`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/apis?keyword=&project=` | 摘要列表（含 `groupName` / `environment` / `source` / `sourceOrder`，不含 params / headers / body）；`keyword` 匹配标题、URL 与分组 |
| GET | `/apis/{name}` | 详情（含 `params` / `headers` / `formFields` / `auth` / `docs`） |
| POST | `/apis` | 新建，body 见下方示例 |
| PUT | `/apis/{name}` | 更新，整条替换 |
| DELETE | `/apis/{name}?confirm=true` | 删除 |
| POST | `/apis/send` | 后端代理发送最终请求，返回状态码、耗时、大小、响应头与响应体（文本或 base64） |
| POST | `/apis/ai/chat` | 对话式 AI 助手：传 `{messages,context}`，用设置里的当前 AI 模型返回 `{reply,suggestion?}`；`suggestion` 可包含 `method/url/params/headers/bodyType/body` 的部分修改；后端按 `context.projectName` / `requestName` 补齐项目环境、当前请求 Swagger 文档与同项目匹配接口文档（匹配不到时给压缩接口清单） |
| POST | `/apis/swagger/import` | 导入 / 同步 Swagger（OpenAPI 3.x / Swagger 2.0 JSON）：`{project,sourceUrl?,swaggerUrl?,content?,environment?,sync?}`，返回 `{sourceUrl,total,created,updated,skipped,removed,removedNames,createdNames,updatedNames}`（`createdNames` / `updatedNames` / `removedNames` 为本次新建 / 更新 / 删除的请求 name）；`sync=true` 会移除文档中已不存在的 SWAGGER 导入接口（手动创建的请求不受影响）；`swaggerUrl` 为要回写到项目的原始地址，`environment` 指定拉取 Swagger 时使用的项目环境 |
| GET | `/apis/history?keyword=&project=&limit=` | 发送历史摘要，按时间倒序；`limit` 默认 50、最大 200 |
| GET | `/apis/history/{name}` | 单条历史详情（含请求快照 `snapshot`） |
| DELETE | `/apis/history/{name}?confirm=true` | 删除单条历史，204 |
| DELETE | `/apis/history?confirm=true` | 清空当前用户全部发送历史，204 |

```json
// POST /api/v1/apis
{
  "title": "上传附件",
  "project": "<项目 name>",
  "groupName": "用户",
  "environment": "开发环境",
  "method": "POST",
  "url": "{{baseUrl}}/api/upload",
  "params": [{"key": "page", "value": "1", "enabled": true}],
  "headers": [{"key": "X-Tenant", "value": "{{tenant}}", "enabled": true}],
  "bodyType": "form-data",
  "body": "",
  "formFields": [
    {"key": "title", "value": "demo", "enabled": true, "kind": "text"},
    {"key": "file", "value": "avatar.png", "enabled": true, "kind": "file"}
  ],
  "auth": {
    "type": "bearer",
    "token": "{{token}}",
    "username": "",
    "password": "",
    "key": "",
    "value": "",
    "location": "header"
  }
}
```

```json
// GET /api/v1/apis/{name} 中的 docs（Swagger 导入 / 同步后填充）
{
  "description": "创建用户",
  "parameters": [
    {
      "name": "id",
      "location": "path",
      "type": "string",
      "required": true,
      "description": "用户 ID",
      "default": "",
      "enum": [],
      "example": "1"
    }
  ],
  "body": {
    "contentType": "application/json",
    "description": "用户信息",
    "example": "{\n  \"name\": \"\"\n}",
    "fields": [
      {
        "name": "name",
        "type": "string",
        "required": true,
        "description": "用户名",
        "default": "",
        "enum": [],
        "example": "张三"
      }
    ]
  },
  "responses": [
    {
      "status": "200",
      "description": "查询成功",
      "contentType": "application/json",
      "example": "",
      "fields": []
    }
  ]
}
```

```json
// POST /api/v1/apis/send（FormData 示例：变量已由前端 / MCP 解析，文件内容用 base64）
{
  "method": "POST",
  "url": "https://dev.example.com/api/upload",
  "params": [{"key": "page", "value": "1", "enabled": true}],
  "headers": [{"key": "Authorization", "value": "Bearer dev-token", "enabled": true}],
  "bodyType": "form-data",
  "body": "",
  "formData": [{"key": "title", "value": "demo", "enabled": true}],
  "files": [
    {
      "key": "file",
      "filename": "avatar.png",
      "contentType": "image/png",
      "dataBase64": "iVBORw0KGgo="
    }
  ],
  "snapshot": {
    "project": "<项目 name>",
    "requestName": "<请求 name>",
    "title": "上传附件",
    "environment": "开发环境",
    "groupName": "用户",
    "method": "POST",
    "url": "{{baseUrl}}/api/upload",
    "params": [{"key": "page", "value": "1", "enabled": true}],
    "headers": [{"key": "X-Tenant", "value": "{{tenant}}", "enabled": true}],
    "bodyType": "form-data",
    "body": "",
    "formFields": [
      {"key": "title", "value": "demo", "enabled": true, "kind": "text"},
      {"key": "file", "value": "avatar.png", "enabled": true, "kind": "file"}
    ],
    "auth": {"type": "bearer", "token": "{{token}}", "location": "header"}
  }
}
```

```json
// 文本响应（200）
{
  "statusCode": 200,
  "statusText": "OK",
  "headers": [{"key": "content-type", "value": "application/json"}],
  "body": "{\"ok\":true}",
  "bodyBase64": null,
  "sizeBytes": 11,
  "durationMs": 120,
  "truncated": false,
  "url": "https://dev.example.com/api/upload?page=1"
}
```

二进制响应时 `body` 为空字符串、`bodyBase64` 为响应字节的 base64（例如 `"AAEC//4K"`），前端据此展示下载入口并优先按响应头 `Content-Disposition`、缺失时按 URL + `Content-Type` 补全扩展名保存（Excel / Word / PPT / PDF / 压缩包等）；`sizeBytes` / `truncated` 按最多 2MB 截断后的实际接收字节计算，二进制被截断时下载文件不完整。

```json
// GET /api/v1/apis/history
[
  {
    "name": "<历史 name>",
    "project": "<项目 name>",
    "requestName": "<请求 name>",
    "title": "上传附件",
    "method": "POST",
    "url": "{{baseUrl}}/api/upload",
    "environment": "开发环境",
    "statusCode": 200,
    "statusText": "OK",
    "durationMs": 120,
    "sizeBytes": 11,
    "error": null,
    "createdAt": "2026-12-16T09:00:00Z"
  }
]
```

```json
// POST /api/v1/apis/ai/chat
{
  "messages": [
    {"role": "user", "content": "帮我写创建用户的 JSON 请求体"}
  ],
  "context": {
    "title": "创建用户",
    "project": "工作台",
    "projectName": "<项目 name>",
    "requestName": "<当前保存的请求 name，可空>",
    "environment": "开发环境",
    "authType": "environment",
    "method": "POST",
    "url": "{{baseUrl}}/api/users",
    "bodyType": "json",
    "body": "",
    "formFields": [{"key": "avatar", "value": "", "enabled": true, "kind": "file", "description": "头像"}],
    "params": [{"key": "debug", "value": "1", "enabled": true, "description": "调试开关"}],
    "headers": [{"key": "Authorization", "value": "*", "enabled": true}],
    "response": {
      "statusCode": 200,
      "statusText": "OK",
      "durationMs": 120,
      "error": "",
      "headers": [{"key": "content-type", "value": "application/json", "enabled": true}],
      "body": "{\"items\":[]}"
    }
  }
}

// 响应
{
  "reply": "已生成创建用户请求体",
  "suggestion": {
    "method": null,
    "url": null,
    "params": null,
    "headers": null,
    "bodyType": "json",
    "body": "{\"name\":\"张三\",\"email\":\"zhangsan@example.com\"}"
  }
}
```

规则：

- `method` 支持 GET / POST / PUT / PATCH / DELETE / HEAD / OPTIONS；`bodyType` 为 `none | json | text | form-data`。`params` / `headers` 为 `{key,value,enabled,description?}` 列表（最多 50），`formFields` 为 `{key,value,enabled,kind,description?}` 列表（`kind` 为 `text | file`，最多 50）；仅 `enabled=true` 且 `key` 非空才生效。`description` 可空，Swagger 导入时保存参数说明；整体替换列表但未带 `description` 时按 `key` 保留已有说明。`params` 项可带 `location: "path"`，表示替换 URL 路径中的 `{key}` 占位符且不会拼接到查询串；不带该字段按查询参数处理。
- `docs` 保存 Swagger 接口文档 `{description,parameters,body,responses}`：`parameters[].location` 为 `path | query | header | cookie`，`body` 为 `{contentType,description,example,fields}`（`example` 优先取显式示例，否则按 Schema 采样生成），`responses[]` 为 `{status,description,contentType,example,fields}`，字段项含 `name/type/required/description/default/enum/example`；说明字段保留 Swagger 里的 Markdown 原文（最长 8000 字），嵌套对象 / 数组按 `a.b[].c` 形式展开最多 6 层、200 个字段，数组字段会带出元素枚举；`PUT /apis/{name}` 传 `docs` 会覆盖，不传则保留已有文档。
- `groupName` 与 `environment` 只在关联项目后保存，否则置空；`groupName` 最长 32，同项目下的请求按分组展示。`auth` 支持 `none`、`environment`（跟随环境默认鉴权；新请求与 Swagger 导入的默认值）、`bearer`（`token`）、`basic`（`username` / `password`）、`apiKey`（`key` / `value`，`location` 为 `header | query`）。
- `{{baseUrl}}`、`{{变量名}}` 替换、环境鉴权继承与自动 Token 获取由前端和 MCP 在调用 `/apis/send` 前完成；后端发送前会用 `params` 中 `location=path` 的项替换 URL 路径占位符 `{key}`（URL 编码，未提供时返回 400「缺少路径参数」），这些项不会拼接到查询串。`environment` 鉴权读取所选环境 `environments[].auth`；环境开启 `autoLogin` 时，客户端先查本地/进程 Token 缓存（浏览器为 localStorage、MCP 为进程内存，按环境配置指纹失效），过期则调用刷新地址、失败再调用登录地址，实际业务请求返回 401 时刷新/重新登录后重试一次。自动登录与刷新调用 `/apis/send` 时带 `skipHistory=true`，不写入发送历史。
- `/apis/send` 还接受 `skipHistory`（默认 `false`）：为 `true` 时成功或失败都不写发送历史；`files` 最多 20 个、单文件 base64 上限约 30M 字符；`formData` 为文本表单字段列表。
- 后端只允许 http/https，超时 30 秒，响应体最多返回 2MB（`truncated=true`）；不会携带工作台登录 Cookie。文本 / 二进制按 Content-Type 与字节内容判断：`text/*`、JSON / XML / YAML / CSV 等按文本返回；图片、音视频、字体、`application/pdf`、`application/vnd.*`（Excel / Word / PPT 等 Office 文档）、压缩包、`application/octet-stream` 以及含 NUL 等控制字符的未知二进制按二进制 base64 返回。
- 每次成功或失败发送都会写入发送历史（`skipHistory=true` 除外）；`snapshot` 为可选请求快照（前端与 MCP 会传，独立调用可省略，服务端会用本次 method/url/params/headers/body 等兜底）。快照不保存文件内容，恢复历史后文件字段需重新选择。每个用户只保留最近 100 条历史。
- Swagger 导入生成的请求 `source=SWAGGER`，默认 `auth.type=environment`，按「方法 + 路径」匹配同步；`tags[0]` 写入 `groupName`；导入路径保留原始末尾斜杠（适配 Django 等要求 trailing slash 的接口）；OpenAPI `multipart/form-data` 或 Swagger 2.0 `formData` 参数会生成 `formFields`（`format: binary` / `type: file` 标为文件）。同时保留接口文档：操作 `description`、path / query / header / cookie 参数说明（类型、必填、默认值、枚举、示例，Markdown 原文不清洗）、请求体说明与字段说明（含嵌套对象 / 数组展开，最多 200 个字段、6 层嵌套）、请求体示例与响应说明 / 字段 / 示例，并写到 `docs` 及 `params` / `headers` / `formFields` 的 `description`。`sync=true` 时覆盖规格字段、分组与 `docs`，保留已选环境与认证设置，并删除该项目下文档中已不存在的 SWAGGER 导入记录（计入 `removed`，name 在 `removedNames` 返回；手动创建请求不受影响）；规格与文档无变化的接口不改写、不计入 `updated`（计入 `skipped`），只有实际变化的接口刷新 `updatedAt`，并在响应的 `updatedNames` 里返回（新建接口在 `createdNames` 返回）；同时记录接口在文档中的顺序 `sourceOrder`（从 0 开始，手动创建为空；仅顺序变化不计入 `updated` 但会静默保存），控制台默认按该顺序展示（同步标记层级：新增在前、已更新其次），`sync=false` 时已存在请求跳过且不删除也不更新顺序。
- 从地址拉取 Swagger 时复用项目环境鉴权：优先使用 `environment` 指定的环境（不传时按 `sourceUrl` 匹配环境 URL 前缀）；`bearer` 使用 `auth.token` 或开启 `autoLogin` 时由服务端调用登录地址获取 Token，`basic` 使用 `username` / `password`，`apiKey` 按 `location` 写入 header 或 query。鉴权字段、登录地址与登录请求体支持 `{{变量}}` 与 `{{baseUrl}}`；拉取仍返回 401/403 时会提示检查环境的默认鉴权与自动登录配置。生成的请求默认环境使用 `environment`（未传时取项目首个带 URL 的环境）。
- `/apis/ai/chat` 使用设置里的当前 AI 模型；`messages` 最多 30 条（服务端取最近 20 条），最后一条必须是用户消息且不能为空；`context` 除 `project`（展示标题）外可传 `projectName`（Project.name）与 `requestName`（当前保存请求 name），后端据此补齐项目环境（`name/url/authType/autoLogin`，不传 token/密码/变量值）、当前请求 Swagger 文档（`docs`）及同项目匹配接口文档（按 method + 路径模板或标题/URL 关键词最多 3 条）；匹配不到时给同项目接口压缩清单（最多 40 条）。请求头/参数/响应头/表单字段若键名命中 `authorization/cookie/token/secret/api-key/password/session` 会在发给模型前脱敏为 `***`，`params/headers/formFields` 保留 `description`；请求体与响应体各截断约 12000 字，工作台补充数据整体截断约 12000 字；模型返回非 JSON 时 `suggestion` 为空、整段文本作为 `reply`。`suggestion` 只包含需要修改的字段，`params/headers` 为完整列表，`bodyType` 仅接受 `json/text/none`；`formFields` 仅作为上下文展示，暂不支持由 suggestion 修改。
- 备份导出/导入包含 API 请求（含分组、FormData 字段、认证、参数 / 字段说明、`docs` 与 Swagger 顺序 `sourceOrder`）、发送历史（最近 100 条，含请求快照与响应元信息）、项目环境变量、环境默认鉴权、自动登录配置与 `swaggerUrl`；客户端 Token 缓存不导出。

## Skill `/skills`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/skills?keyword=&project=` | 摘要列表（含内置技能） |
| POST | `/skills?overwrite=true` | multipart `file`，zip ≤10MB |
| GET | `/skills/{name}` | 详情（含文件内容） |
| PUT | `/skills/{name}` | 更新元信息与正文 |
| PUT | `/skills/{name}/projects` | `{projects:[...]}` |
| DELETE | `/skills/{name}?confirm=true` | 删除 |
| GET | `/skills/{name}/download` | 导出 zip |
| GET | `/skills/{name}/file?path=` | 单个文件 |

zip 规则：去掉共同外层目录后找 `SKILL.md`（大小写不敏感）；根目录单个视为一个 Skill，否则按目录拆分。同名 slug 默认跳过，`overwrite=true` 时覆盖。

内置技能：服务端把 `repo-wiki` 和 `archify` 作为内置技能，对所有账号只读可见，不落库、不按用户复制（`source=BUILTIN`、`builtin=true`）。
列表会把它和自己导入的技能合并；同 slug 的用户副本会被内置版本覆盖，列表只显示内置。内置技能的 PUT / DELETE 返回 400 `BUILTIN_SKILL`；备份导出不包含内置技能。

## 项目 Wiki

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/projects/{project}/wiki/generate` | 入队生成任务，返回 `{id,status:"queued",...}`；body `{repoId?, scope?, mode?}` |
| GET | `/projects/{project}/wiki/status?repo=` | 对比仓库当前 HEAD 与 Wiki 已生成版本 |
| GET | `/projects/{project}/wiki/jobs/latest` | 该项目最近一次任务 |
| GET | `/projects/{project}/wiki/jobs/{job_id}` | 任务详情，前端轮询 |
| POST | `/projects/{project}/wiki/jobs/{job_id}/cancel` | 中断排队/运行中的任务，状态转 `cancelled`（`stage=已中断`） |
| POST | `/projects/{project}/wiki/jobs/{job_id}/retry-failed` | 仅重试该任务失败的页面，复用本轮规划，不重跑其他页面 |
| GET | `/projects/{project}/wiki` | 架构页摘要列表 |
| GET | `/projects/{project}/wiki/{slug}` | 架构页详情 |
| GET | `/projects/{project}/wiki/{slug}/raw` | 原始 HTML（带安全响应头） |
| PUT | `/projects/{project}/wiki/{slug}` | 覆盖保存一页 |
| DELETE | `/projects/{project}/wiki/{slug}?confirm=true` | 删除一页 |

生成参数：`scope` 可选 `all|diagrams|docs|flows|overview|states`；`mode` 可选 `full`（默认）或
`incremental`。`incremental` 会读取上次生成保存的规划信息和仓库 `HEAD` 差异，只重建受影响的
业务域文档及其关联流程 / 状态图；没有历史规划、仓库不是 git、变更文件无法归属已知业务域或
变更超过 60 个文件时自动回退为全量生成（忽略 `scope`）。完整生成成功后会把规划信息写入
`workspace_project_wiki_state`；部分页面失败时不推进版本，失败页的规划与失败清单保存在任务
`result` 里，可用 `retry-failed` 只重做失败页；重试成功后若整套规划的页面标题都对上当前已存
页面，会再清理旧页并推进版本。

生成提示词会附带工作台业务背景：项目标题 / 模块 / 标签 / 说明，并声明仅作辅助参考、与源码冲突时以源码为准；不再读取工作台笔记（业务规则与状态流转由项目 Wiki 自身覆盖）。

`status` 返回：
`{project, repo, currentRevision, wikiRevision, stale, dirty, changedFiles[], changedCount, reason, hasPages, pageCount}`。
`reason` 为 `up_to_date | stale | no_pages | not_git | no_baseline | diff_unavailable`；
`dirty=true` 表示工作区有未提交改动，但 Wiki 只读取已提交代码（脏工作区会从 HEAD 拉干净 worktree）。

任务状态：`queued` → `running` → `done` / `failed` / `cancelled`。任务落 `workspace_jobs`，worker 抢占执行；
单机默认应用内嵌 worker，多实例时设 `WORKER_ENABLED=false` 并单独运行 `python -m app.worker`。
失败按指数退避重试，默认最多 3 次；`stage/done/total/current/pages` 用于前端进度。
取消由 API 把任务状态改为 `cancelled`，执行它的 worker 每秒轮询发现后中止生成协程（含在途 AI 请求），
不记为失败、不重试；worker 每 30 秒回收心跳超时的运行中任务。

## 附件 `/attachments`

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/attachments` | multipart `file`，单个 ≤32MB；服务端代理上传；返回 id/url/filename/contentType/size/sha256/textStatus |
| POST | `/attachments/presign` | `{filename,contentType,size,sha256}` → `{mode:"existing"|"direct"|"proxy", url?, attachment?, uploadUrl?, headers?, token?, expiresIn?}` |
| POST | `/attachments/complete` | `{token}`；校验 HMAC 令牌、对象大小 / SHA-256 后落元数据，返回附件 |
| GET | `/attachments?keyword=&limit=` | 当前用户的附件列表（倒序，最多 500） |
| GET | `/attachments/{id}/text` | 读取抽出的文本与 `textStatus`，给 RAG / AI 用 |
| GET | `/attachments/{id}` | **不带 API 前缀**，笔记里的文件 URL；按 owner 鉴权，图片 / PDF 内联，其他类型下载；S3 后端 302 到预签名 URL |

存储：`STORAGE_BACKEND=s3` 时 key 为 `attachments/<owner 摘要>/<sha 前两位>/<sha><扩展名>`，落在 MinIO / 阿里云 OSS；`local` 时落在 `data/` 下。同一用户相同内容自动去重。
预签名直传流程：`presign` 拿 PUT URL（含 HMAC 完成令牌）→ 浏览器直接 PUT 对象存储 → `complete` 校验大小 / SHA-256 并登记元数据；同内容已存在时 `presign` 直接返回 `mode=existing`，不重复上传。本地后端或客户端回退时返回 `mode=proxy`，改走 `POST /attachments`。

```json
// POST /api/v1/attachments/presign
{
  "filename": "design.pdf",
  "contentType": "application/pdf",
  "size": 102400,
  "sha256": "<64位十六进制 sha256>"
}
```

```json
// 响应（direct）
{
  "mode": "direct",
  "uploadUrl": "http://127.0.0.1:9000/personal-workspace/attachments/...?...",
  "method": "PUT",
  "headers": { "Content-Type": "application/pdf" },
  "token": "<HMAC token>",
  "expiresIn": 900
}
```

文本类文件上传时就抽出 `text`（超过 2MB 截断并标 `truncated`）；PDF / Office 标 `pending`，图片标 `unsupported`，等后续接解析器 / OCR。
历史 `/uploads/{name}` 仍可访问（要求登录），可用 `scripts/migrate_uploads.py` 回填元数据和文本；已有本地新附件用 `scripts/migrate_attachments_to_s3.py` 同步到对象存储。

## 图片 `/images`

旧入口，保留兼容：`POST /images`，multipart `file`，仅图片、≤8MB。返回 `{"url": "/attachments/<uuid>"}`，文件同样进附件表。

## 工具箱 `/toolbox`

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/toolbox/ocr` | 识别截图中的文字（Windows 本机 OCR，不联网、不保存图片） |

```json
// POST /api/v1/toolbox/ocr
{
  "imageBase64": "data:image/png;base64,iVBORw0KGgo..."
}
```

```json
{
  "text": "Hello OCR 2026\n截图识别测试：订单号 A-1024"
}
```

`imageBase64` 可带 `data:image/...;base64,` 前缀或纯 Base64，支持 PNG / JPEG / BMP / GIF，解码后最大 15MB。服务在 Windows 本机调用 Windows OCR（优先 `zh-Hans-CN`，否则用户配置语言）按原图换行返回纯文本；非 Windows 返回 503 `OCR_UNAVAILABLE`，超时返回 504 `OCR_TIMEOUT`。

## RAG 索引 `/rag`

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/rag/reindex` | 重建当前用户的笔记和附件索引，返回 notes/attachments/chunks 数量 |
| GET | `/rag/stats` | 已索引片段数与来源数 |

笔记保存、附件上传（文本类）会自动切块写入 `workspace_chunks`；检索先用纯 Python BM25（中文按字符 bigram），不依赖 pgvector。

## 搜索 `/search`

```
GET /api/v1/search?q=培训
```

```json
{
  "q": "培训",
  "hits": [
    { "type": "todo", "name": "...", "title": "完成考试详情页", "meta": "培训系统 / 考试" },
    { "type": "api", "name": "...", "title": "上传接口", "meta": "培训系统" }
  ]
}
```

命中类型按固定顺序返回：`todo`、`project`、`command`、`note`、`diagram`、`api`，每类最多 8 条；API 请求匹配标题、URL、方法与分组，`meta` 为关联项目标题（未关联时为 `API`）。`q` 最长 100 字。

## 变更同步 `/changes`

```
GET /api/v1/changes?since=0&limit=200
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

- `GET /backup` → zip（`manifest.json` + `data.ndjson` + `attachments/`）；包含待办、项目、快捷命令、文档/学习笔记、图/学习图、API 请求与发送历史、附件（含未被正文引用的附件）、Skill（不含内置）、项目 AGENTS、Git 提交与分支摘要、项目 Wiki 页面与增量状态、笔记文件夹归属、设置、笔记模板与会话时间戳；默认不包含任何关联的本地文件夹。不包含保险箱、账号/会话/API 令牌、RAG 分块（导入后按内容重建）、同步日志、任务队列与后台审计
- `POST /backup/export` → 导出含关联本地文件夹的备份 ZIP。multipart 字段：`includeProjectFolders=true|false`（默认 `true`，读取项目 `repos[].localPath` 指向的可读目录，完整打包项目文件（包含 `.git`），最多 20000 个文件、单文件 400MB、总计 400MB，只跳过 `node_modules` / `__pycache__` / `.venv` / `venv` / `dist` / `build` / `target` / `.next` / `.nuxt` 等依赖与构建产物目录；同项目多仓库时 `local_folders.json` 记录 `repoId` 并分别打包）、可选 `notebookFolder` 与多个 `localFiles`（filename 为相对路径，来自笔记页关联的本地文件夹，只打包 Markdown / `.excalidraw` 与 Markdown 引用的图片）。ZIP 额外含 `local_folders.json` 与 `local_folders/<n>.zip`（记录 `kind=project|notebook`），响应头 `X-Local-Folders` / `X-Local-Folders-Skipped`
- `POST /backup?replace=true` → multipart `file`，返回各类计数（待办、项目、命令、文档、图、Skill、AGENTS、Git 历史、架构页）；`replace=true` 先清空当前用户数据（含文档模板与附件元数据）再导入，完成后重建当前用户检索索引。若 ZIP 含 `local_folders.json`：`kind=project` 的目录解压到数据目录 `imported-repos/<owner>/<项目标题>-<项目短 id>/<仓库名>/`，并写回对应项目仓库的 `repos[].localPath`；`kind=notebook` 或旧备份（无 `kind`）按原目录树导入为笔记页云端文件夹（study 用途，Markdown 引用图片转附件），不写入本机磁盘
- `GET /backup/snapshots` → 服务器端备份列表（name、filename、kind、size、counts、createdAt，倒序）
- `POST /backup/snapshots` → 立即创建一份 `MANUAL` 备份（ZIP 存 `data/backups/<name>.zip`）
- `GET /backup/snapshots/{name}/download` → 下载备份 ZIP
- `POST /backup/snapshots/{name}/restore?replace=true&backupFirst=true` → 恢复；默认覆盖，且先创建一份 `PRE_RESTORE` 备份
- `DELETE /backup/snapshots/{name}?confirm=true` → 删除记录和文件
- 自动备份：设置里 `autoBackupEnabled` / `autoBackupTime` / `autoBackupKeep`，调度器每天到点创建 `AUTO` 备份，只清理超出保留份数的最旧 `AUTO`；`MANUAL`、`PRE_RESTORE` 不自动删除

## 报告与页面接口 `/workspace/api`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET/PUT | `/settings` | 用户设置 JSON；含 `aiModels[]`（最多 10 个）、`currentModelId` 与 `aiFeatureModels`（功能到模型 id 的分配，键为 `report` / `todo_import` / `note_edit` / `note_summary` / `wiki` / `api_chat`，未配置跟随当前模型），旧 `aiBaseUrl/aiModel/aiApiKey` 镜像当前模型；自动报告 / 备份配置也在这里 |
| GET | `/report-defaults` | 内置报告要求与三种模板 |
| POST | `/ai-test` | `{baseUrl,model,apiKey}` → `{ok,model,latencyMs,reply}` |
| GET/PUT | `/note-templates` | `templates` 为 null 表示从未保存 |
| POST | `/note-summary` | `{title?,content,note?}` → `{summary}`；带 `note` 时回写摘要，并把所属项目/模块/标签作为背景 |
| POST | `/ai-import` | `{text,project?}` → `{rows:[...]}` |
| POST | `/report` | `{view,start,end,modelId?}` → `{title,content,todo}`；`view` 为 `week|month|year`；周报/月报会取上一期报告标题对应文档的「下周/下月工作计划」章节作对照与承接依据（只取计划章节、截断约 2000 字）；工作素材只包含 `purpose=work` 文档，学习笔记不参与；旧别名 `report-v2`…`report-v6` 仅保留兼容不列入 schema |

`/api/v1/report` 是同参数的旧报告入口别名（tag `legacy`）。

## 管理后台 `/admin/api`（仅管理员）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/admin/api/users` | 用户列表，含 `lastActiveAt`、`sessionCount`、`apiTokenCount` |
| POST | `/admin/api/users` | `{username,password,displayName?,role?}` 创建 |
| PATCH | `/admin/api/users/{id}` | 改显示名称、角色、停用；不能停用或降级自己 |
| POST | `/admin/api/users/{id}/reset-password` | `{password}`，同时吊销该用户会话 |
| POST | `/admin/api/users/{id}/force-logout` | 注销该用户全部登录会话（不能对自己操作） |
| POST | `/admin/api/users/{id}/revoke-tokens` | 吊销该用户全部 API 令牌，返回 `{revoked}` |
| GET | `/admin/api/stats` | 用户数 / 管理员数 / 停用数 + 请求量、错误数、平均耗时 |
| GET | `/admin/api/status` | 运行状态：版本、运行时长、数据库连通、数据目录占用、调度器与下次报告 / 备份时间 |
| GET/PUT | `/admin/api/system/settings` | 服务级设置；当前支持 `registrationEnabled` 注册开关（持久化到 `data/server-settings.json`，未写入时取环境变量默认值） |
| GET | `/admin/api/audit?category=&q=&minutes=&limit=` | 管理员操作与登录失败审计（`category=admin|login`），含 `stats` 累计计数 |
| GET | `/admin/api/logs?limit=&user=&path=&status=&method=&minutes=&minDurationMs=` | 最近调用记录与统计（最近 1000 条，落盘在 `data_dir/logs/request-logs.jsonl`，重启保留）；`status=error` 表示 4xx/5xx |
| GET | `/admin/api/logs/export?format=json|csv&...` | 按当前筛选导出调用日志（CSV 带 UTF-8 BOM） |
| GET | `/admin/api/endpoints` | 按分类整理的现有可调用接口列表，含中文名称、路径参数、请求体 JSON 骨架、查询参数说明与 multipart 文件字段 |
| POST | `/admin/api/call` | `{method,path,body?,files?}`，以当前管理员身份执行自身接口；`files: [{field,filename,contentBase64}]` 支持 multipart 上传 |

`/admin/api/call` 只允许 `/api/v1/` 和 `/workspace/api/` 前缀，防止被当成任意 HTTP 代理。管理员操作（创建 / 停用 / 改角色 / 重置密码 / 强制下线 / 吊销令牌 / 注册开关）和登录失败（密码错误、停用账号、频率限制）写入 `workspace_admin_audit` 表。

页面：`GET /admin`，非管理员 403，未登录跳登录页。
页面布局：左侧栏（用户 / 日志 / 调试 / 操作审计 / 系统状态）+ 顶栏实时健康状态 + 统计卡片；用户操作走行尾菜单与弹窗，日志点击行打开右侧详情抽屉（可复制 curl）；接口调试左侧按分类展示现有接口，选中后自动填入请求体模板、路径参数与查询参数（如 DELETE 的 `confirm=true`），multipart 接口提供文件选择。

## 指标

`GET /metrics` 返回 Prometheus 文本格式，需要管理员身份。指标是进程内计数（请求量、状态码、耗时），重启归零，不列入 OpenAPI schema。

## 页面

| 路径 | 说明 |
|---|---|
| `/login`、`/register` | 登录 / 注册表单 |
| `/workspace` | 工作台外壳，注入用户名和快捷键 |
| `/logout` | 清会话并回登录页 |
| `/healthz` | 健康检查；执行数据库 `SELECT 1`，不可用时返回 503 `{"status":"degraded"}` |
| `/docs` | OpenAPI 交互文档（Swagger UI，含应用说明、标签分组、接口摘要与详细说明、统一错误结构与模型字段说明 / 示例） |
| `/admin` | 管理后台页面（仅管理员） |
