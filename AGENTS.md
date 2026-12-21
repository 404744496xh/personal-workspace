# 仓库约定（个人工作台）

本仓库是一个独立的自托管工作台：`server/` 是唯一后端，`web/` 是前端，`mcp/` 是 MCP 服务；`archive/legacy-plugin/` 是已归档的历史插件实现，不参与当前构建。

| 路径 | 内容 | 状态 |
|---|---|---|
| `server/` | 独立 Python 服务（FastAPI）：功能完整，本地在跑 | 唯一在用的后端 |
| `web` | Vue 3 + Vite 前端（`server` 直接服务其 `build/dist`） | 继续维护 |
| `mcp` | MCP 工具（TypeScript） | 继续维护 |
| `archive/legacy-plugin` | 历史插件实现（Java 21 + WebFlux） | 已归档，不再修改、不参与构建 |
| `skills/` | 内置 `repo-wiki` 技能源文件 | 供服务端读取 |
| `README.md` | 项目总览、架构、快速开始 | 持续更新 |

## 常用命令

前端（在 `web/` 下执行，改完必须跑）：

```bash
export PATH="/d/DevEnv/FlyEnv-Data/app/nodejs/v26.15.0:$PATH"
./node_modules/.bin/vue-tsc --noEmit
node scripts/copy-vditor.mjs && node scripts/copy-excalidraw.mjs && ./node_modules/.bin/vite build   # 产物 build/dist 供 server 直接服务；Excalidraw 字体必须一起复制
```

- 本机 Node 由 FlyEnv 安装，不在系统 PATH 里
- 前端没有单测设施，验证靠 `vue-tsc` + `vite build` + 手动点

后端（Python，在 `server/` 下执行）：

```bash
uv sync
uv run alembic upgrade head          # 迁移；alembic.ini 必须保持纯 ASCII，否则中文 Windows 按 GBK 读取报错
uv run watchfiles --filter python "uv run uvicorn app.main:app" app  # 改 .py 自动重启；uvicorn --reload 在 Windows 上只打印 Reloading 不重启
uv run pytest                         # 接口测试，跑在内存 SQLite 上
uv run ruff check .
```

MCP（在 `mcp/` 下执行）：

```bash
export PATH="/d/DevEnv/FlyEnv-Data/app/nodejs/v26.15.0:$PATH"
npm run build
npm test
```

本机快速预览（SQLite + 固定令牌）：

```bash
DATABASE_URL=sqlite+aiosqlite:///./dev.db WORKSPACE_TOKEN=dev-token \
  AUTO_REPORT_ENABLED=false uv run uvicorn app.main:app --port 8765
```

打开 `http://127.0.0.1:8765/workspace`，首次用 `/register` 建账号（第一个用户是管理员）后登录；不想建账号可在浏览器控制台执行 `document.cookie='workspace_token=dev-token; path=/'`，该令牌会以 `WORKSPACE_OWNER` 身份直达页面。

## 跨项目硬约束

- **业务 API 前缀 `/api/v1`**：JSON 字段保持 camelCase；页面网关在 `/workspace/api`；附件媒体地址 `/attachments/{id}` 不带前缀。前端 `web/src/shared/api.ts` / `web/src/features/<域>/api.ts` 和 MCP `mcp/src/api.ts` 共用路径和字段，不各自造语义。
- **`archive/legacy-plugin` 已归档**：不再发版、不加功能、不改行为。
- **数据源唯一**：同一时间只有一个权威库（PostgreSQL；测试用内存 SQLite）。
- 涉及行为改动要跑对应侧的测试：后端 `uv run pytest`，前端 `vue-tsc` + `vite build`，MCP `npm run build`。

## 目录结构（按功能模块）

- 后端 `server/app/`：`core/` 基础设施（含 `openapi.py` 统一补充 Swagger 文档）、`shared/` 跨模块工具、`modules/<域>/` 每域自包含 `router.py` / `service.py` / `models.py` / `schemas.py` / `views.py`（管理后台页面与静态资源在 `modules/admin/`）；路由装配在 `router.py`，模型注册在 `models.py`，独立 worker 入口 `worker.py`，任务分发在 `modules/jobs/runner.py`。新代码放进对应域，不要按技术层平铺。
- 前端 `web/src/`：`features/<域>/` 放该域的视图、专属组件、领域工具与 `api.ts` / `types.ts`；`shared/` 放通用 UI 原语（`components/ui/`）、请求封装（`api.ts`）、共享类型与跨域工具；`App.vue` 只做外壳和导航。
- 前后端业务域同名（如 `todos`、`projects`、`notes`、`wiki`），域间依赖用显式 import，新增业务域两边同步建目录。

## 细则

- Python 子项目规范见 [server/AGENTS.md](server/AGENTS.md)
- 架构/接口/部署文档见 [server/docs/](server/docs/README.md)
- 项目总览与快速开始见 [README.md](README.md)
- Swagger / OpenAPI 文档由 `server/app/core/openapi.py` 统一增强（应用说明、标签分组、统一错误响应与鉴权）；新增或修改接口时必须在路由上写 `summary` + 中文 docstring 说明，给查询参数与 schema 字段补 `description`，保持 `uv run pytest tests/test_platform.py::test_openapi_documentation` 通过
- `skills/` 存工作台技能的源文件（如 `repo-wiki`）；导入时用 `server/scripts/pack-skill.py` 打包，再 POST `/api/v1/skills?overwrite=true`
- 项目 Wiki（`/projects/{project}/wiki`）存两类内容：archify 渲染的架构图 / 流程图 / 状态图 HTML，以及服务端生成的说明文档页；前端在项目卡片的「项目 Wiki」里按总览 / 业务域 / 流程 / 状态查看
- 生成走服务端自己的能力：设置里配好 AI 接口后，项目 → 项目架构 → 生成；依赖本机 `node` 与 archify 技能目录（可用 `ARCHIFY_DIR` 覆盖），失败重试和进度都在 `/wiki/jobs/*`。架构图必须给 `pos/size`（archify 无自动布局），生成器按固定三层排布
- 附件默认走 S3 兼容对象存储（本地 MinIO / 云 OSS）预签名直传，本地磁盘可回退；RAG 当前是 `workspace_chunks` + BM25，接口与分块结构保持稳定以便后续接 embedding / pgvector
