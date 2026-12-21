# server/ 约定（独立 Python 服务）

本目录是个人工作台的唯一后端（FastAPI）。浏览器页面、MCP 与脚本都通过这里的 `/api/v1` 接口访问数据。

## 技术栈

| 组件 | 选型 | 说明 |
|---|---|---|
| 运行时 | Python 3.12（本机 3.12.8） | 用 `uv` 管理，不直接往系统 Python 装依赖 |
| Web | FastAPI + Pydantic v2 | 全异步 |
| ORM / 迁移 | SQLAlchemy 2.x async + Alembic | 不引入 SQLModel 作为基座 |
| 数据库 | PostgreSQL（生产 / 开发）；SQLite 仅测试 | 目标可用 PG18；pgvector 尚未接入 |
| 定时任务 | APScheduler 3.x | 4.0 是 pre-release，禁止使用 |
| 异步任务 | `workspace_jobs` + DB worker | `FOR UPDATE SKIP LOCKED`；单机可内嵌 worker |
| 对象存储 | S3 兼容协议（boto3） | MinIO 本地 / 阿里云 OSS 生产；本地磁盘回退 |
| 测试 | pytest + httpx.AsyncClient | 内存 SQLite |
| 代码风格 | ruff（format + lint） | |

依赖版本以 `pyproject.toml` 为准，升级前先读 release notes。

## Python 版本策略

当前锁 **3.12**：

- 本机默认就是 3.12.8，AI / 对象存储依赖在 3.12 上的 wheel 最齐全；
- 3.12 的安全支持到 2028-10，个人项目够用；
- FastAPI 0.166 要求 ≥3.11，3.12 完全满足。

升级到 3.14 的触发条件（满足后再动）：

1. `asyncpg`、`SQLAlchemy`、`pydantic-core` 在 3.14 有官方 Windows wheel；
2. 全部测试在该版本下通过；
3. 命令：`uv python pin 3.14` → `uv sync` → `uv run pytest`。

不要为了"用新版本"提前升。

## 目录结构

```
server/
  app/
    main.py          # FastAPI 入口、中间件、生命周期、/healthz、/metrics
    router.py        # /api/v1 业务路由与 /workspace/api 页面网关装配
    worker.py        # 独立 worker 进程入口（python -m app.worker）
    models.py        # 汇总导入全部 SQLAlchemy 模型（供 Alembic 与建表）
    pages.py         # 登录 / 注册 / 工作台 HTML 外壳
    core/            # 基础设施：config / db / deps / errors / openapi / storage / object_store /
                     # upload_token / server_settings / audit / metrics / ai / schemas
    shared/          # 跨模块通用工具（text）
    modules/         # 按功能域组织，每个域自包含
      todos/         # router.py / service.py / models.py / schemas.py / views.py
      projects/      # 项目、状态时间线、项目 Agent、Git 历史与同步
      notes/         # 文档、模板、AI 导入与摘要
      diagrams/      # Excalidraw 图
      commands/      # 快捷命令
      skills/        # Skill 包与内置技能读取
      wiki/          # 项目 Wiki、repo-wiki 生成与仓库扫描
      backup/        # 备份快照导入导出
      attachments/   # 附件与旧图片上传兼容入口
      rag/           # 切块、BM25 检索与索引重建
      reports/       # 报告生成与默认模板
      settings/      # 用户设置与 AI 连接测试
      jobs/          # 任务队列、worker 循环、调度器
      search/        # 全局搜索
      changes/       # 变更同步日志
      admin/         # 管理后台接口、审计、系统状态、page.py 与 static/ 后台页面资源
      auth/          # 账号、会话、API 令牌
      vault/         # 端到端加密保险箱：只存取密文与密钥包裹头，不接 AI / 搜索 / 备份
  migrations/        # Alembic
  tests/             # 按模块分子目录；跨模块集成用例留在 tests/ 根目录
  pyproject.toml
```

## 命令

```bash
uv sync
uv run uvicorn app.main:app --reload
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "描述"
uv run ruff check . && uv run ruff format .
uv run pytest
```

## 编码约定

- 函数必须有类型注解；对外模型用 Pydantic，不用裸 dict 传递。
- **Swagger 文档**：路由装饰器写 `summary`（中文一句话），函数写中文 docstring 说明规则与参数；查询参数用 `Query(description=...)`，Schema 字段用 `Field(description=...)`，关键模型给 `model_config` 示例。应用级说明、标签分组、401/403/400 错误响应由 `app/core/openapi.py` 统一补充。
- 路由层只做参数校验和响应组装，业务逻辑放同模块的 `service.py`，SQL 只出现在模型或 repository 层。
- 新增功能放进对应 `app/modules/<域>/`，路由、服务、模型、Schema、响应转换（`views.py`）就近放置；跨域依赖显式从目标模块导入，基础设施放 `core/`，跨域工具放 `shared/`。
- 新增 SQLAlchemy 模型后，在 `app/models.py` 里导入注册，Alembic 才能发现它。
- **对外 JSON 保持 camelCase**：内部 Python 用 snake_case，通过 Pydantic alias 转换，不要改前端和 MCP 已经在用的字段名。
- 时间统一存 UTC，输出 ISO 8601。
- 错误响应沿用现有结构（`status` / `message`），不要另造格式。
- 配置只走环境变量（`pydantic-settings`），密钥不写库、不写日志、不进代码。
- AI 调用统一走 OpenAI 兼容接口，`base_url` / `model` / `api_key` 可配置，不绑定厂商。

## 附件存储

- 新附件默认走 S3 兼容对象存储（MinIO / 阿里云 OSS）：key `attachments/<owner 摘要>/<sha 前两位>/<sha><扩展名>`；`STORAGE_BACKEND=local` 回退本地 `data/attachments/`。元数据在 `workspace_attachments`，同 owner 相同内容去重。
- 浏览器预签名直传：`POST /api/v1/attachments/presign` → PUT `uploadUrl` → `POST /api/v1/attachments/complete`（HMAC 令牌校验）；读取 `GET /attachments/{id}`（不带 API 前缀）按 owner 鉴权后 302 到短时预签名 URL。
- `text`/`text_status` 是 RAG 的输入：文本类上传时抽取，PDF/Office 标 `pending`，图片标 `unsupported`。
- 历史 `data/uploads/` 文件用 `scripts/migrate_uploads.py` 回填，不要自动迁移；本地新附件迁移到对象存储用 `scripts/migrate_attachments_to_s3.py`。

## 异步任务

- 长任务写 `workspace_jobs`，不要在请求里 `create_task` 或只放进程内存；worker 用 `FOR UPDATE SKIP LOCKED` 抢占。
- 任务必须有幂等入队、心跳/超时回收、指数退避重试；进度写 `progress`，结果写 `result`。
- 单机默认 `WORKER_ENABLED=true` 内嵌 worker；多实例关掉它，单独跑 `python -m app.worker`。
- 新增任务类型时在 `app/modules/jobs/runner.py` 的 `dispatch` 里加 handler，不要在 API 路由里写执行逻辑。
- 定时任务（自动报告/自动备份）只负责入队，不要在调度器里直接执行；入队用 advisory lock + 幂等 subject。

## 检索（RAG）

- 当前实现：笔记/附件自动切块到 `workspace_chunks`，纯 Python BM25（中文 bigram）检索；不依赖 pgvector。
- 换向量检索时只替换 `app/modules/rag/service.py` 的检索实现，保持 `/rag/*` 接口和分块表不变。
- embedding 走 API，不在服务器本地加载模型。
- 后续升级时向量维度先固定 **1024**（pgvector HNSW 索引上限 2000 维），一期做稠密检索 + rerank，二期再加关键词路和 RRF 融合。

## 部署

- 单机推荐 `uvicorn --workers 1`；多实例可共跑（调度器 advisory lock + 任务队列），但调用日志、`/metrics`、登录限速仍是进程内状态。
- PG 用独立库；前置 nginx，静态资源由应用托管或 nginx 直出。
- 对象存储桶需允许工作台域名 CORS；`S3_PUBLIC_ENDPOINT` 填浏览器可达地址。

## 内置技能

- `repo-wiki`（仓库 `skills/`）和本机 `archify` 由 `app/modules/skills/builtin.py` 从磁盘读取，对所有账号只读可见。
- 不落库、不按用户复制；同 slug 的用户副本被内置版本覆盖，备份不导出内置技能。
- 找不到源目录时静默跳过；`BUILTIN_SKILLS_ENABLED=false` 可整体关闭。

## 禁止

- 不要在 `server/` 里引入 Java / Gradle 构建。
- 不要为了跑通测试修改已有断言或压类型错误；行为冲突先说明再定。
- 不要引入多个权威数据源或双写。
