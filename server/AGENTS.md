# server/ 约定（独立 Python 服务）

本目录是把个人工作台从 Halo 插件拆出来的独立服务。迁移完成前插件仍是在线版本，两边对同一套 API 语义负责。

## 技术栈

| 组件 | 选型 | 说明 |
|---|---|---|
| 运行时 | Python 3.12（本机 3.12.8） | 用 `uv` 管理，不直接往系统 Python 装依赖 |
| Web | FastAPI + Pydantic v2 | 全异步 |
| ORM / 迁移 | SQLAlchemy 2.x async + Alembic | 不引入 SQLModel 作为基座 |
| 数据库 | PostgreSQL 18 + pgvector 1.0 | 用 `pgvector/pgvector:1.0.0-pg18` 镜像，官方 `postgres:18` 不带扩展 |
| 定时任务 | APScheduler 3.x | 4.0 是 pre-release，禁止使用 |
| 测试 | pytest + httpx.AsyncClient | |
| 代码风格 | ruff（format + lint） | |

依赖版本以 `pyproject.toml` 为准，升级前先读 release notes。

## Python 版本策略

当前锁 **3.12**，理由：

- 本机默认就是 3.12.8，插件侧联调、AI 依赖在 3.12 上的 wheel 最齐全；
- 3.12 的安全支持到 2028-10，个人项目够用；
- FastAPI 0.166 要求 ≥3.11，3.12 完全满足。

升级到 3.14 的触发条件（满足后再动）：

1. `asyncpg`、`SQLAlchemy`、`pydantic-core` 在 3.14 有官方 Windows wheel；
2. 全部测试在该版本下通过；
3. 命令：`uv python pin 3.14` → `uv sync` → `uv run pytest`。

不要为了"用新版本"提前升，这类迁移的收益远小于踩依赖坑的成本。

## 目录结构

```
server/
  app/
    main.py          # FastAPI 入口、生命周期
    config.py        # pydantic-settings，全部配置来自环境变量
    db.py            # engine / session
    models/          # SQLAlchemy 模型
    schemas/         # 请求 / 响应模型
    api/             # 路由，按实体分文件
    services/        # 业务逻辑：报告、导入、备份、技能
    ai/              # embedding、检索、agent 编排
  migrations/        # Alembic
  tests/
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
- 路由层只做参数校验和响应组装，业务逻辑放 `services/`，SQL 只出现在模型或 repository 层。
- **对外 JSON 保持 camelCase**：内部 Python 用 snake_case，通过 Pydantic alias 转换，不要改前端和 MCP 已经在用的字段名。
- 时间统一存 UTC，输出 ISO 8601；与插件现有字段保持一致。
- 错误响应沿用现有结构（`status` / `message`），不要另造格式。
- 配置只走环境变量（`pydantic-settings`），密钥不写库、不写日志、不进代码。
- AI 调用统一走 OpenAI 兼容接口，`base_url` / `model` / `api_key` 可配置，不绑定厂商。

## 检索（RAG）

- 向量维度固定 **1024**：pgvector 的 HNSW 索引上限 2000 维，超过要换 `halfvec`，不值得。
- 一期只做稠密检索 + rerank，二期再加关键词路和 RRF 融合，避免提前踩 PG18 中文分词扩展的兼容问题。
- embedding 走 API，不在服务器本地加载模型（2C2G 内存不够）。
- 增量索引按 `updated_at` 轮询 + 软删除标记，不引入 outbox / CDC。

## 部署

- `uvicorn --workers 1`：内存紧，且 APScheduler 在多 worker 下会每个进程各跑一份。
- PG 用独立库和独立容器，不碰 Halo 的数据库。
- 前置 nginx，静态资源直出。

## 禁止

- 不要在 `server/` 里引入 Java / Gradle 构建。
- 不要为了跑通测试修改已有断言或压类型错误；行为冲突先说明再定。
- 不要在插件和独立服务之间做双写，切换前只保留一个权威数据源。
