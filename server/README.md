# personal-workspace-server

个人工作台唯一后端：FastAPI + SQLAlchemy async + PostgreSQL + Alembic，提供 `/api/v1` 业务接口、`/workspace/api` 页面网关、工作台静态页、管理后台与异步任务 worker。

- 项目总览与功能清单：[../README.md](../README.md)
- 详细文档：[docs/README.md](docs/README.md)（架构 / 接口 / 账号与安全 / 部署）
- 开发约定：[AGENTS.md](AGENTS.md)

## 快速开始

```bash
uv sync
cp .env.example .env
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 8765
```

打开 `http://127.0.0.1:8765/workspace`，首次访问 `/register` 创建账号（第一个用户是管理员）。接口文档在 `/docs`，管理后台在 `/admin`。

开发时可用 watchfiles 自动重启（Windows 上 `uvicorn --reload` 只打印 Reloading 不重启）：

```bash
uv run watchfiles --filter python "uv run uvicorn app.main:app" app
```

SQLite 快速预览（不依赖 PostgreSQL）：

```bash
DATABASE_URL=sqlite+aiosqlite:///./dev.db WORKSPACE_TOKEN=dev-token \
  AUTO_REPORT_ENABLED=false uv run uvicorn app.main:app --port 8765
```

前端构建产物由本服务直接托管，改完 `web` 后需重新构建：

```bash
cd ../web
pnpm build
```

## 目录结构

```text
app/
  main.py            应用装配、中间件、生命周期、/healthz、/metrics
  router.py          /api/v1 路由与 /workspace/api 页面网关装配
  worker.py          独立 worker 入口（python -m app.worker）
  models.py          汇总导入全部模型，供 Alembic 与建表注册
  pages.py           登录 / 注册 / 工作台 HTML 外壳与静态资源路径
  core/              配置、DB、依赖、错误、OpenAPI 文档、存储、对象存储、上传令牌、AI、审计、指标
  shared/            跨模块通用工具（text）
  modules/<域>/      router / service / models / schemas / views 自包含
    auth/ projects/ todos/ notes/ diagrams/ commands/ skills/ wiki/
    reports/ rag/ attachments/ backup/ jobs/ search/ changes/ settings/ admin/（含后台 page.py 与 static/）
migrations/          Alembic 迁移（alembic.ini 保持纯 ASCII）
scripts/             本机 MinIO、附件迁移、Skill 打包等运维脚本
tests/               接口测试（内存 SQLite）
docs/                架构 / 接口 / 认证 / 部署
```

## 核心能力

### 业务模块

- **项目**：生命周期状态与状态历史、模块重命名同步、项目 AGENTS.md、关联仓库、Git 历史导入与本地同步。
- **待办**：优先级、项目 / 模块、截止日期、循环任务、完成 / 不用处理、来源（人工 / Agent）。
- **文档**：Markdown、模板、AI 导入 / 润色 / 摘要、关联项目 / 待办；报告以文档形式保存。
- **图 / 命令 / Skill**：Excalidraw 场景、快捷命令、Skill ZIP 导入导出与项目关联；内置 `repo-wiki` / `archify` 对全部账号只读可见，不落库、不按用户复制。
- **项目 Wiki**：扫描本地 Git 仓库生成架构图与说明文档，任务落队列；增量更新按上次规划与 HEAD 差异重建受影响业务域，失败回退全量。
- **AI 报告**：周报 / 月报 / 年终总结，按项目汇总素材与阶段变更；报告模板和通用写作要求保存在用户设置；自动报告 / 自动备份由调度器每分钟检查并幂等入队。
- **搜索 / 备份 / 变更**：全局搜索（待办 / 项目 / 命令 / 文档）、ZIP 导入导出、服务器端备份快照（手动 / 自动 / 恢复前）、变更同步日志。

### 附件与对象存储

- `STORAGE_BACKEND=local` 落本地 `data/attachments/`；`s3` 走 S3 兼容对象存储（MinIO / 阿里云 OSS）。
- 新附件内容寻址：`attachments/<owner 摘要>/<sha 前两位>/<sha><扩展名>`，同 owner 相同内容去重，元数据存 `workspace_attachments`。
- 预签名直传：`POST /attachments/presign` → 浏览器 PUT `uploadUrl` → `POST /attachments/complete`（校验 HMAC 完成令牌、对象大小与 SHA-256）；若同内容已存在，`presign` 直接返回 `mode=existing`。
- 读取 `GET /attachments/{id}` 按 owner 鉴权，S3 后端 302 到短时预签名 URL。
- 文本类上传时抽取 `text` 供 RAG 使用；PDF / Office 标 `pending`，图片标 `unsupported`。
- 历史 `data/uploads/` 文件由带鉴权的 `/uploads/{name}` 兼容路由读取；`scripts/migrate_uploads.py` 回填元数据，`scripts/migrate_attachments_to_s3.py` 同步本地新附件到对象存储。
- 本机 MinIO：Windows 可运行 `scripts/minio.cmd`，S3 API `http://127.0.0.1:9000`，控制台 `http://127.0.0.1:9001`，数据在 `data/minio`。

### 异步任务与多实例

- 长任务写 `workspace_jobs`，不在请求里 `create_task` 或只放进程内存。worker 用 `FOR UPDATE SKIP LOCKED` 抢占，带心跳、超时回收、指数退避重试和幂等去重。
- 单机默认 `WORKER_ENABLED=true` 内嵌 worker；多实例关闭它，单独运行 `uv run python -m app.worker`（`--once` 处理一个任务后退出）。
- 调度器（APScheduler，每分钟检查）只负责把自动报告 / 自动备份写入任务队列，用 PostgreSQL advisory lock 串行化，并按周期 / 日期做幂等 subject；自动任务失败不重试，避免重复打扰。
- 任务类型分发在 `app/modules/jobs/runner.py`；新增任务类型时加 handler，不在路由里写执行逻辑。

### RAG

- 笔记保存、附件上传（文本类）自动切块进 `workspace_chunks`，旧数据可用 `POST /api/v1/rag/reindex` 重建。
- 当前用纯 Python BM25（中文按字符 bigram）检索，不依赖 pgvector；暂不暴露问答接口。
- 换向量检索时只替换 `app/modules/rag/service.py` 的检索实现，保持 `/rag/*` 接口和分块表不变。

### 账号与管理后台

- `/register` 开放注册（可关闭）；用户名 3–32 位，密码至少 10 位含字母和数字；第一个用户为 `admin`。
- 会话 Cookie `workspace_session`（HttpOnly、SameSite=Lax、HTTPS 下 Secure，30 天滑动过期）；个人 API 令牌 `pat_` 用 `Authorization: Bearer` 调用。
- 所有业务查询按 `owner == 当前用户名` 过滤；跨用户资源返回 404。
- 管理员访问 `/admin`：用户管理、调用日志、操作审计、接口调试、系统状态与注册开关；`GET /metrics` 输出 Prometheus 文本（仅管理员）。

## 命令

```bash
uv sync
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "描述"
uv run watchfiles --filter python "uv run uvicorn app.main:app" app
uv run pytest -q
uv run ruff check .
uv run ruff format .
```

## 实现边界

- 生产使用 PostgreSQL；测试跑内存 SQLite，主要路径均有覆盖。
- 未配置 AI 接口时 CRUD 不受影响，AI 相关接口返回 `503 AI_UNAVAILABLE`。
- 调用日志在内存保留最近 1000 条并落盘到 `data_dir/logs/request-logs.jsonl`，重启不会丢（多实例不共享）；`/metrics` 是进程内计数；管理员操作与登录失败审计写数据库。
- 历史 `/uploads/{name}` 未回填元数据时无法校验 owner，只要求登录且依赖文件名不可猜；运行 `scripts/migrate_uploads.py` 后按 owner 校验。
- 没有邮件服务，忘记密码需管理员重置或后续接入邮件通道。
- PDF / Office 文本抽取、embedding / pgvector / rerank 尚未接入，见根 README 的后续方向。

## 部署

仓库内没有 compose 文件，按 [docs/deploy.md](docs/deploy.md) 使用 systemd + nginx 手工部署：

- 应用以 `uvicorn --workers 1` 运行（单机推荐），前面挂 nginx。
- 多实例部署时应用设 `WORKER_ENABLED=false`，单独运行 `python -m app.worker`。
- 对象存储可本机 MinIO 或云端 S3 兼容服务（如阿里云 OSS），切换只改环境变量，数据库 key 不变。
