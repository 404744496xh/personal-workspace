# 个人工作台（独立服务版）

把待办、项目、文档、快捷命令和 Skill 收进一个页面，数据按用户隔离。功能与 Halo 插件版一致，区别是不再依赖 Halo，可以独立部署。

**状态**：功能完整，本地已验证。线上仍是 Halo 插件（`../plugin/src`），独立服务尚未接管流量。

功能清单见仓库根目录 [README.md](../README.md)，两边保持同一套行为。

详细文档在 [docs/](docs/README.md)：架构、接口、账号、部署、迁移。

## 架构

```
web (Vue 3)  ──┐
mcp (TS)     ──┼──> FastAPI  ──> PostgreSQL 18 + pgvector
               │        └──> OpenAI 兼容接口（对话 / embedding / rerank）
agent        ──┘
```

- 前端和 MCP 直接调用独立服务，路径前缀沿用 `/apis/api.workspace.halo.run/v1alpha1`，迁移时只改 base URL。
- AI 能力（报告、导入、检索、agent 编排）放在 `app/ai/`，不与核心 CRUD 耦合。

## 技术栈

| 组件 | 选型 |
|---|---|
| 语言 | Python 3.12（uv 管理） |
| Web 框架 | FastAPI + Pydantic v2 |
| 数据访问 | SQLAlchemy 2.x async + Alembic |
| 数据库 | PostgreSQL 18 + pgvector 1.0 |
| 定时任务 | APScheduler 3.x |
| 前端 | Vue 3 + Vite（复用 `../plugin/ui`） |
| MCP | TypeScript（复用 `../plugin/mcp`） |

## 快速开始

```bash
cd server
uv sync
cp .env.example .env        # 填数据库和 AI 接口配置
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

打开 `http://127.0.0.1:8765/workspace` 进入工作台，`/docs` 查看接口。

本地 PostgreSQL（推荐，和线上一致）：

```bash
createdb -U postgres workspace
DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:5432/workspace uv run alembic upgrade head
```

本机没有 PostgreSQL 时也可以用 SQLite 快速跑：

```bash
DATABASE_URL=sqlite+aiosqlite:///./dev.db WORKSPACE_TOKEN=dev-token AUTO_REPORT_ENABLED=false uv run alembic upgrade head
DATABASE_URL=sqlite+aiosqlite:///./dev.db WORKSPACE_TOKEN=dev-token AUTO_REPORT_ENABLED=false uv run uvicorn app.main:app --port 8765
```

## 配置

全部通过环境变量提供（别名见 `app/config.py`）：

| 变量 | 说明 |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://user:pass@host:5432/workbench` |
| `WORKSPACE_REGISTRATION` | 是否开放注册，默认 `true` |
| `WORKSPACE_TOKEN` | 兼容用的旧单令牌，映射到 `WORKSPACE_OWNER`；新部署建议改用账号 |
| `WORKSPACE_OWNER` | 旧单令牌对应的用户名 |
| `AI_BASE_URL` | OpenAI 兼容地址，例如 `https://api.siliconflow.cn/v1` |
| `AI_MODEL` | 对话模型名 |
| `AI_API_KEY` | 接口密钥 |
| `WORKSPACE_DATA_DIR` | 图片、技能包、备份的落盘目录，默认 `./data` |
| `PUBLIC_BASE_URL` | 对外根地址，用于拼附件 URL；留空用相对路径 |
| `AI_TIMEOUT_SECONDS` | AI 请求超时，默认 80 秒 |
| `AUTO_REPORT_ENABLED` | 是否启动自动报告调度，默认开启 |
| `HALO_BASE_URL` | 博客地址，配置后代理文章接口（导入/关联文章仍依赖 Halo） |
| `HALO_TOKEN` | Halo 管理员令牌，只保存在服务端 |

密钥只放环境变量，不提交到仓库。

## 账号与登录

- **注册**：`/register` 开放注册，用户名 3–32 位小写字母/数字/`_`/`-`，密码至少 10 位且含字母和数字；第一个注册的用户是管理员
- **登录**：`/login`，成功后写入 HttpOnly + SameSite=Lax 会话 Cookie，30 天滑动过期
- **接口**：`POST /auth/register`、`POST /auth/login`、`POST /auth/logout`、`GET /auth/me`、`POST /auth/password`
- **MCP / 脚本**：`POST /auth/tokens` 生成 `pat_` 令牌，请求头 `Authorization: Bearer <token>`；可随时吊销。客户端指向本服务的方法见 `plugin/mcp/README.md` 的「指向独立服务」
- **用户隔离**：业务表的 owner 就是用户名，所有查询按当前登录用户过滤
- **关闭注册**：`WORKSPACE_REGISTRATION=false`，已有账号不受影响
- 没有邮件服务，忘记密码需要直接改库或由管理员重置

## 管理后台

管理员登录后访问 `/admin`，或从设置 → 账号 → 「打开管理后台」进入：

- 用户：创建、停用/启用、改角色、重置密码
- 调用日志：最近 1000 条接口调用，按用户/路径筛选，5 秒自动刷新
- 接口调试：以当前管理员身份直接调用工作台接口，查看状态码、耗时和响应体

## 实现进度

已实现（前端可以直接指向本服务，页面与插件版一致）：

- 项目、待办、文档、快捷命令、Skill、项目 Agent：完整 CRUD 与筛选
- 搜索、变更同步、备份导入导出、图片上传、AI 报告、AI 导入、文档摘要、AI 润色
- 设置（快捷键 / AI / 报告模板 / 自动报告）、文档模板
- 账号注册登录、会话 Cookie、个人 API 令牌、按用户隔离；`/workspace` 页面与静态资源、Halo 文章代理

说明与限制：

- 文章导入 / 关联仍走 Halo：需要配置 `HALO_BASE_URL` 和 `HALO_TOKEN`，未配置时该功能报"不可用"，其余功能不受影响
- AI 功能需要在页面设置里填 Base URL、模型、API Key；未配置时返回 503，不影响 CRUD
- 生产必须用 PostgreSQL；测试用内存 SQLite，两边差异已在测试里覆盖主要路径
- 自动报告用 APScheduler，多 worker 会重复执行，部署固定 `--workers 1`

## 部署

```bash
docker compose -f deploy/docker-compose.yml up -d
```

- 数据库用 `pgvector/pgvector:1.0.0-pg18` 镜像，独立于 Halo 的 PostgreSQL。
- 应用以 `uvicorn --workers 1` 运行，前面挂 nginx 反代。
- 最低建议 4C4G：2C2G 上 Halo、PostgreSQL 和本服务同时常驻会触发 swap。

## 从 Halo 迁移

1. 从 Halo 的 PostgreSQL `extensions` 表导出 `apiVersion` 为 `workspace.halo.run/v1alpha1` 的记录（Todo / Project / Note / QuickCmd / Skill / ProjectAgents / SyncLog）。
2. 用迁移脚本转换到独立表，校验条数与字段。
3. 前端和 MCP 的 base URL 指向新服务，观察一段时间。
4. 稳定后再下线插件。

一次性切换，不做双写。

## 后续计划

以下都是规划，**当前未实现**，也不影响现有功能。

### RAG 检索

- 目标：用语义检索替换现在的全量内存子串匹配，先覆盖笔记和报告，再考虑博客文章
- 一期：切片 → bge-m3（1024 维）→ pgvector → rerank；接口沿用 `/search`，前端和 MCP 不需要改
- 二期：加关键词路，用 RRF 融合；中文分词扩展的 PG18 兼容性要先用实测确认
- 增量索引：按 `updated_at` 轮询（1–5 分钟）+ 软删除标记，不引入 outbox / CDC
- 明确不做：服务器本地跑 embedding 模型、单独部署 Qdrant / Chroma
- 向量维度锁 1024：pgvector 的 HNSW 索引上限 2000 维，超过要换 `halfvec`，不值得

### Agent

- 工具层继续用 MCP（TypeScript），入口指向独立服务的 API，agent 不直连数据库
- 不引入 LangChain / LangGraph；简单工具循环直接写，需要类型化和结构化输出时用 pydantic-ai
- 首批场景：待办整理、周报 / 月报生成；只读优先，写入走受控工具
- 模型全部走 OpenAI 兼容 API，服务器只做编排，不跑本地模型

### 其他

- 数据迁移完成、独立服务稳定后再下线 Halo 插件，期间只保留一个权威数据源
- 部署需要 4C4G：2C2G 上 Halo、PostgreSQL 和本服务同时常驻会触发 swap

## 相关文档

- 仓库约定：[../AGENTS.md](../AGENTS.md)
- 开发规范：[AGENTS.md](AGENTS.md)
- 完整功能说明：[../README.md](../README.md)
