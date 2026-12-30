# 个人工作台（Personal Workspace）

面向个人与小团队的自托管 AI 工作台：把项目、待办、文档、图表、快捷命令、Skill、项目 Wiki 和 AI 报告收进一个服务。多用户数据隔离，浏览器页面与 MCP Agent 共用同一套 API。

- 后端：Python 3.12 + FastAPI + SQLAlchemy async + PostgreSQL + Alembic
- 前端：Vue 3 + TypeScript + Vite + Tailwind CSS + Vditor + Excalidraw
- 集成：TypeScript MCP（stdio）+ OpenAI 兼容模型接口 + S3 兼容对象存储（MinIO / 阿里云 OSS）
- 接口统一前缀：`/api/v1`

## 功能

| 模块 | 说明 |
|---|---|
| 概览 | 日历 / 趋势 / 待办统计、到期汇总、进行中待办、项目状态卡片 |
| 待办 | 优先级、项目 / 模块、截止日期、循环任务、完成 / 不用处理、Agent 来源标记 |
| 项目 | 生命周期状态与阶段历史、环境 URL（默认开发 / 测试 / 生产）、环境变量与环境默认鉴权 / 自动登录、模块、标签、关联仓库、AGENTS.md、Git 历史导入与本地同步 |
| 文档 | 应用文档（独立存储在 `workspace_notes`），文档页只展示应用文档：Vditor 编辑、模板、AI 摘要与润色、关联项目 / 待办；正文可用 `excalidraw` 代码块引用图名 / 标题或直接内嵌 `.excalidraw` JSON，渲染为只读预览并可点击打开编辑；报告也保存为文档 |
| 笔记 | 学习笔记与学习图的独立入口（分表存储在 `workspace_notebook_notes` / `workspace_notebook_diagrams`，不含项目 / 标签 / 待办字段；笔记与学习图编辑器均不显示这些属性入口）：用真正的文件夹树整理，支持文件夹嵌套、拖拽移动、右键新建 / 重命名 / 删除、搜索与类型筛选，多标签打开并复用文档与图编辑器；支持打开并关联本地文件夹（File System Access API：只加载 `.md` / `.markdown` / `.excalidraw` 并直接写回原文件，忽略其他文件；本地文件夹根节点以「本地」标记与云端文件夹/笔记/图同层显示在左侧同一棵树，根节点可拖动排序并记住顺序，本地文件与云端内容共用标签页与编辑器，搜索同时覆盖两边；关联句柄存在浏览器 IndexedDB，刷新或下次进入自动恢复，权限失效时显示「需授权」并可点击重新授权，也可在根节点菜单去掉关联且不删除本地文件；可在数据备份中勾选一并导出）导入导出同时支持云端与本地文件夹并在菜单里明确目标：云端导入导出 Markdown / Excalidraw / ZIP（ZIP 保留文件夹树，忽略其他文件，Markdown 引用的图片转为附件保存，导出时图片随包并改写为相对链接）；本地文件夹支持导出 ZIP 或单文件（单文件 Markdown 会把本地图片内联为 data URI；ZIP 保留目录树与引用图片的相对路径），也支持导入 Markdown / Excalidraw / ZIP（同样只保留笔记、图与图片，保留相对路径，跳过已有文件不覆盖），本地导出的 ZIP 也可直接导入云端；删除文件夹时其中的学习笔记和图自动移到上一级，不删除内容 |
| 图 | 应用图（独立存储在 `workspace_diagrams`）的 Excalidraw 场景，与文档放在同一列表按项目 / 状态 / 标签 / 待办 / 类型筛选，支持关联项目、模块与待办 |
| 快捷命令 | 分类命令片段，关联项目后可按项目筛选 |
| API | 按项目保存和调试 HTTP 请求：方法 / URL / 参数 / 请求头 / JSON、文本或 FormData（含文件上传）请求体（JSON 支持源码 / 表格填写，表格按接口文档列出字段与说明，留空不传），Bearer / Basic / API Key 认证与请求分组；项目环境 URL、环境变量、环境默认鉴权与自动获取 Token（过期刷新 / 登录、401 重试），请求认证默认「跟随环境」；支持 cURL 粘贴解析、Swagger / OpenAPI JSON URL 或文件导入与同步（地址拉取复用环境默认鉴权与自动登录），同步只改写实际变化的接口并排到列表前面、移除文档中已不存在的导入接口（手动创建的请求不受影响），同时给本次更新 / 新增的接口加会话级标记（关闭标签页消失），请求侧栏支持分类 / 列表视图切换（搜索框内集成方法筛选，项目筛选与方法选择会记住），默认按 Swagger 文档顺序排列（新增在已更新前，同层按文档顺序），并可按最近使用或更新时间（新→旧 / 旧→新）排序；「文档」标签按字段树展示参数、请求体与响应文档，渲染 Markdown 说明、Enum、默认值与示例并支持请求体示例切换；保留接口说明、参数说明、请求体与响应文档；后端代理发送并展示状态、耗时、大小、响应体 / 响应头（发送后才显示并支持收起，发送后不自动放大），请求体 JSON 编辑器与响应体 JSON 语法高亮（行号、颜色、括号配对），响应内容查找、原始 / 美化切换与文本 / 二进制下载（二进制优先按 Content-Disposition / Content-Type 生成正确文件名与扩展名，含 Excel / Office / PDF / 压缩包等）；请求体（JSON）与响应体可通过侧边「JSON 工具」格式化、压缩、树视图查看并写回，也可携带当前内容进入工具箱 JSON 工作台联动编辑与回写；自动保存最近 100 条发送历史（可恢复、删除、清空），并接入全局搜索与 MCP |
| 工具箱 | 浏览器本地运行的开发者工具：JSON 工作台 / 对比、Base64 / URL 编解码、JWT 解码、哈希 / HMAC、UUID、随机密码、文本 Diff / 正则 / 整理 / 命名转换、时间戳、URL 解析、颜色转换，以及截图 OCR（截取屏幕 / 粘贴 / 选图，调用 Windows 本机 OCR 识别中英文，图片只发到本机服务、不上传云端）；输入不上传、不持久化 |
| 保险箱 | 在「设置 → 保险箱」中，端到端加密的密码与密钥：主密码只在浏览器参与 PBKDF2 派生，条目用 AES-256-GCM 在本地加解密，服务端只存密文；解锁一次后本次页面会话内无需重复输入，刷新、关闭标签或点「锁定」后重新输入；支持分类、登录密码 / API Key（含高德地图、AI 服务商等预设）/ SSH / 数据库 / 服务器 / 支付 / 恢复码等类型，本地搜索、显示与复制（复制 30 秒后清剪贴板）、强密码生成、更改主密码、加密备份导出与恢复；旧版免密密钥首次打开时引导设置主密码迁移；不进入搜索、RAG、报告、普通备份与 MCP |
| Skill | ZIP 导入导出、按项目关联；内置 `repo-wiki` / `archify` 对所有用户只读可见 |
| 项目 Wiki | 基于仓库代码生成架构图 / 流程图 / 状态图与说明文档；支持增量更新和后台任务进度 |
| AI 报告 | 周报 / 月报 / 年终总结，按项目汇总；模板与通用写作要求可配置；支持定时自动生成（月报可选当月最后一个工作日） |
| 检索索引 | 笔记与附件自动切块，纯 Python BM25 检索，支持重建索引 |
| 附件 | S3 兼容对象存储预签名直传、内容寻址去重、历史本地存储回退、文本抽取状态 |
| 备份 | ZIP 导入导出、服务器端快照（手动 / 自动 / 恢复前），自动备份保留份数；导出覆盖待办、项目、命令、文档、图、API 请求与发送历史、附件（含未引用附件）、Skill、AGENTS、Git 提交与分支、Wiki 页面与增量状态、笔记文件夹、设置与模板；默认不含保险箱、账号会话令牌、浏览器本地偏好与本地文件夹。导出时勾选「同时导出关联的本地文件夹」才打包项目本地文件夹（完整导出代码、资源与 `.git`，跳过依赖与构建目录）与笔记页关联本地文件夹（仅 Markdown / Excalidraw 及引用图片）；导入后项目文件夹落到数据目录 `imported-repos/` 并关联回项目 `localPath`，笔记文件夹还原为笔记页云端文件夹，检索索引自动重建 |
| 账号与后台 | 注册登录、会话 Cookie、个人 API 令牌、按 owner 隔离；管理员用户管理、调用日志、操作审计、接口调试、系统状态与指标 |
| MCP | 通过个人令牌让 AI 客户端读写待办、项目、文档、图、命令、API 请求、Skill、Wiki，并使用搜索 |

## 架构

```mermaid
flowchart LR
  Web["Vue 3 SPA"] -->|"/api/v1 + /workspace/api"| API["FastAPI"]
  MCP["MCP (stdio)"] -->|"/api/v1 + Bearer PAT"| API
  API --> PG[("PostgreSQL")]
  API --> OBJ[("S3 兼容对象存储\nMinIO / OSS")]
  API --> AI["OpenAI 兼容接口"]
  Scheduler["APScheduler"] -. "入队" .-> Jobs[("workspace_jobs")]
  API -. "入队" .-> Jobs
  Worker["内嵌 / 独立 Worker"] -->|"FOR UPDATE SKIP LOCKED"| Jobs
  Worker --> PG
  Worker --> OBJ
  Worker --> AI
```

- 浏览器与 Agent 只访问 FastAPI，不直连数据库。
- 长任务（自动报告、自动备份、项目 Wiki 生成）写入 `workspace_jobs`，由 worker 抢占执行；单机默认应用内嵌 worker，多实例时关闭内嵌并单独运行 `python -m app.worker`。
- 调度器只负责到点入队，用 PostgreSQL advisory lock 串行化 + 幂等 subject 保证多实例不重复。
- 交互式 AI 调用（文档润色、导入、手动生成报告）同步执行，错误直接返回。

## 关键设计与面试可讲点

1. **多租户隔离从查询层做死**
   业务表 `owner` 存用户名，所有查询强制带当前身份；跨用户读取统一返回 404，不暴露资源是否存在。登录密码用 Argon2id，会话与个人令牌只存 SHA-256 摘要和过期时间，支持令牌吊销、管理员强制下线。

2. **附件对象存储 + 预签名直传**
   新附件存 S3 兼容对象存储，key 为 `attachments/<owner 摘要>/<sha 前两位>/<sha><扩展名>`，同 owner 相同内容自动去重。上传链路：`presign` 返回带 HMAC 完成令牌的 PUT URL（同内容已存在直接返回 `existing`）→ 浏览器直传对象存储 → `complete` 校验大小 / SHA-256 后写入元数据；下载经 owner 鉴权后 302 到短时预签名 URL。本地磁盘仍可作 `STORAGE_BACKEND=local` 回退，历史 `uploads/` 走兼容路由。

3. **数据库任务队列，而不是进程内后台任务**
   `workspace_jobs` 记录状态、payload、progress、result、attempts、`locked_until`。worker 用 `FOR UPDATE SKIP LOCKED` 并发抢占，带心跳超时回收、指数退避重试、按 subject 幂等入队；调度器与 worker 解耦后，自动报告 / 备份 / Wiki 生成在多实例下安全运行。

4. **RAG 索引先跑通，再替换检索实现**
   笔记和文本附件自动切块到 `workspace_chunks`，支持 `/rag/reindex` 全量重建；当前检索用纯 Python BM25（中文按字符 bigram）。分块表与检索实现解耦，后续接 embedding + pgvector / rerank / RRF 时只替换检索层；问答或 agent 入口等后续再加。

5. **模块化单体，边界清晰**
   后端 `app/core/`（基础设施）、`app/shared/`（跨模块工具）、`app/modules/<域>/`（自包含 `router` / `service` / `models` / `schemas` / `views`）；前端 `src/features/<域>/` 与 `src/shared/`；前后端业务域同名。对外 JSON 统一 camelCase，内部 Python 全 snake_case，通过 Pydantic alias 转换。

6. **可观测性与工程化**
   每个请求带 `X-Request-ID`；`/metrics` 输出 Prometheus 文本（管理员权限）；管理后台保留调用日志（最近 1000 条，落盘到数据目录，重启保留）与数据库操作审计；GitHub Actions 分别跑后端 pytest + ruff、前端类型检查 + 构建、MCP 构建。

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.12、FastAPI、Pydantic v2、SQLAlchemy 2 async、Alembic、uv |
| 数据库 | PostgreSQL（生产与开发），SQLite 内存库仅用于接口测试 |
| 异步任务 | APScheduler 3（只入队）+ DB 队列 + worker 进程 |
| 对象存储 | boto3 + S3 兼容协议（MinIO 本地 / 阿里云 OSS 生产） |
| 检索 | `workspace_chunks` + 纯 Python BM25（中文 bigram） |
| 前端 | Vue 3、TypeScript、Vite、Tailwind CSS 4、Vditor、Excalidraw |
| MCP | TypeScript、`@modelcontextprotocol/sdk`、Zod |
| 质量 | pytest、httpx、ruff、vue-tsc、GitHub Actions |

## 目录结构

```text
server/                    FastAPI 后端（唯一后端）
  app/
    main.py                应用装配、中间件、生命周期、健康检查、/metrics
    router.py              /api/v1 业务路由与 /workspace/api 页面网关装配
    worker.py              独立异步任务 worker 入口
    models.py              汇总注册全部 SQLAlchemy 模型
    pages.py               登录 / 注册 / 工作台 HTML 外壳
    core/                  配置、DB、依赖、错误、OpenAPI 文档、存储、对象存储、上传令牌、AI、审计、指标
    shared/                跨模块通用工具
    modules/               按业务域自包含：auth / projects / todos / notes / diagrams /
                           commands / apis / skills / wiki / reports / rag / attachments / backup /
                           jobs / search / changes / settings / admin（含管理后台页面与静态资源）
  migrations/              Alembic 迁移
  scripts/                 本机 MinIO、附件迁移、Skill 打包等脚本
  docs/                    架构 / 接口 / 账号与安全 / 部署
  tests/                   接口测试（内存 SQLite）
web/                       Vue 3 前端（features/<域> + shared）
mcp/                       MCP stdio 服务（TypeScript）
archive/legacy-plugin/     已归档的历史 Java 插件实现，不参与当前构建
skills/                    内置 Skill 源文件（repo-wiki）
```

## 快速开始

前置：Python 3.12+ 与 [uv](https://docs.astral.sh/uv/)、PostgreSQL（开发可先用 SQLite）、Node.js 20+、可选 MinIO。

### 1. 后端

```bash
cd server
uv sync
cp .env.example .env          # 按需填数据库、AI、对象存储配置
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

不想先装 PostgreSQL 时可用 SQLite 快速预览：

```bash
cd server
DATABASE_URL=sqlite+aiosqlite:///./dev.db AUTO_REPORT_ENABLED=false \
  uv run alembic upgrade head
DATABASE_URL=sqlite+aiosqlite:///./dev.db AUTO_REPORT_ENABLED=false \
  uv run uvicorn app.main:app --port 8000
```

### 2. 前端

```bash
cd web
pnpm install
pnpm build                    # 产物 build/dist 由 server 直接托管
```

### 3. 打开工作台

访问 `http://127.0.0.1:8000/workspace`，首次到 `/register` 建账号（第一个注册用户是管理员）。接口交互文档在 `/docs`（Swagger UI，含应用说明、标签分组、全部接口中文摘要 / 说明、统一错误结构与模型示例），管理后台在 `/admin`。

### 4. MCP（可选）

```bash
cd mcp
npm install
npm run build
```

在客户端配置环境变量 `WORKSPACE_BASE_URL=http://127.0.0.1:8000` 与 `WORKSPACE_TOKEN_FILE=<保存 pat_ 令牌的文件>`，详见 [mcp/README.md](mcp/README.md)。

## 常用配置

完整列表见 [server/docs/deploy.md](server/docs/deploy.md)。

| 变量 | 说明 |
|---|---|
| `DATABASE_URL` | PostgreSQL 连接串；测试用 `sqlite+aiosqlite://` |
| `WORKSPACE_DATA_DIR` | 本地数据目录（回退附件、历史图片、备份、Wiki 临时文件、技能包） |
| `WORKSPACE_REGISTRATION` | 是否开放注册，默认 `true`；公网建议关闭 |
| `STORAGE_BACKEND` | `local` 本地磁盘；`s3` 使用 S3 兼容对象存储 |
| `S3_ENDPOINT` / `S3_PUBLIC_ENDPOINT` | 对象存储服务端地址 / 浏览器可达地址 |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_BUCKET` / `S3_REGION` | 对象存储凭证与 bucket；bucket 不存在时启动自动创建 |
| `S3_FORCE_PATH_STYLE` / `S3_PRESIGN_EXPIRES` | MinIO 通常 `true`；预签名有效期秒数 |
| `UPLOAD_SIGNING_KEY` | 预签名上传完成令牌 HMAC 密钥；留空回落 `WORKSPACE_TOKEN` |
| `AI_BASE_URL` / `AI_MODEL` / `AI_API_KEY` | OpenAI 兼容接口；页面设置可覆盖 |
| `AUTO_REPORT_ENABLED` | 是否启动自动报告 / 自动备份调度，默认 `true` |
| `WORKER_ENABLED` / `WORKER_POLL_SECONDS` | 单机内嵌 worker 开关与轮询间隔 |
| `BUILTIN_SKILLS_ENABLED` / `BUILTIN_SKILLS_DIR` | 内置 `repo-wiki` / `archify` 技能开关与源目录 |
| `LOCAL_GIT_ENABLED` | 是否允许本地仓库 Git 同步，默认 `true` |
| `GIT_BINARY` / `GIT_EXECUTABLE` / `NODE_BINARY` | 外部命令路径；默认按进程 PATH、Windows 注册表 PATH 与常见安装目录自动探测 |
| `ARCHIFY_DIR` / `WIKI_MAX_DOMAINS` | 项目 Wiki 生成依赖目录与单次生成业务域上限 |

密钥只放环境变量或本地 `.env`，不要提交到仓库。

## 测试与构建

```bash
# 后端
cd server
uv run pytest -q
uv run ruff check .

# 前端
cd web
pnpm typecheck
pnpm build

# MCP
cd mcp
npm run build
npm test
```

CI 配置在 `.github/workflows/ci.yml`，分为 `server`、`web`、`mcp` 三个任务。

## 文档

| 文档 | 内容 |
|---|---|
| [server/docs/architecture.md](server/docs/architecture.md) | 分层、模块职责、数据模型、任务队列、对象存储、RAG 与边界 |
| [server/docs/api.md](server/docs/api.md) | `/api/v1`、`/workspace/api`、管理后台接口清单与示例 |
| [server/docs/auth.md](server/docs/auth.md) | 注册登录、会话、个人令牌、角色与用户隔离 |
| [server/docs/deploy.md](server/docs/deploy.md) | 环境变量、PostgreSQL、MinIO/OSS、systemd、nginx、备份 |
| [server/README.md](server/README.md) | 后端服务开发说明与常用命令 |
| [mcp/README.md](mcp/README.md) | MCP 客户端配置与工具说明 |

## 后续方向

- 检索升级：embedding + pgvector、rerank、关键词 / 向量 RRF 融合与离线评测集
- 附件解析：PDF / Office 文本抽取、图片 OCR，按 `text_status` 增量建索引
- 可观测性：集中指标与日志、任务队列后台面板
- 部署：提供 compose 与端到端测试，降低本地和云端启动成本
