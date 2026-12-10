# 仓库约定（个人工作台）

一个仓库放两个实现，迁移期并存：

| 路径 | 内容 | 状态 |
|---|---|---|
| `plugin/` | Halo 插件：Java 21 + WebFlux，前端 Vue 3 + Vite，MCP 用 TypeScript | 线上在用 |
| `server/` | 独立 Python 服务（FastAPI）：功能完整，本地已验证 | 待接管线上 |
| `docs/` | README 截图资源 | |
| `README.md` | 插件功能与发布说明 | |

## 常用命令

插件（JDK 21，在 `plugin/` 下执行）：

```bash
export PATH="/d/DevEnv/FlyEnv-Data/app/nodejs/v26.15.0:$PATH"
cd plugin
JAVA_HOME="D:/devtool/PyCharm 2025.1/jbr" ./gradlew build --offline
```

- 本机 Node 由 FlyEnv 安装，不在系统 PATH 里，必须手动加，否则 `pnpmSetup` 会失败
- 清过 `.gradle` 后首次构建还要加 `$PWD/.gradle/pnpm/pnpm-latest` 到 PATH，因为 `pnpmInstall` 找不到自己刚装的 pnpm

- 产物：`plugin/build/libs/personal-workspace-<version>.jar`
- 前端构建由 Gradle 的 `buildFrontend` 任务驱动，不要单独跑 `ui` 构建冒充完整产物
- MCP 在 `plugin/mcp/`，独立用 npm 构建，不参与 Gradle

独立服务（Python，在 `server/` 下执行）：

```bash
uv sync
uv run alembic upgrade head          # 迁移；alembic.ini 必须保持纯 ASCII，否则中文 Windows 按 GBK 读取报错
uv run uvicorn app.main:app --reload  # 默认 8000 端口
uv run pytest                         # 55 个接口测试，跑在内存 SQLite 上
uv run ruff check .
```

本机快速预览（SQLite + 固定令牌）：

```bash
DATABASE_URL=sqlite+aiosqlite:///./dev.db WORKSPACE_TOKEN=dev-token \
  AUTO_REPORT_ENABLED=false uv run uvicorn app.main:app --port 8765
```

打开 `http://127.0.0.1:8765/workspace`，用 `dev-token` 登录。

## 跨项目硬约束

- **API 契约固定**：路径前缀统一 `/apis/api.workspace.halo.run/v1alpha1`，JSON 字段保持 camelCase。前端 `plugin/ui/src/api.ts` 和 MCP `plugin/mcp/src/api.ts` 只应改 base URL，不应改路径和字段。
- **插件是在线版本**：未确认前不要改 `plugin/src`、`plugin/ui` 的行为；迁移期两边要实现同一套语义。
- **数据源唯一**：同一时间只有一个权威库。从 Halo `extensions` 表迁移到独立库时，先导出、校验条数、再切换，不要双写。
- 涉及行为改动要跑对应侧的测试；插件的构建和升级按 `README.md` 的发布流程。

## 细则

- Python 子项目规范见 [server/AGENTS.md](server/AGENTS.md)
- 架构/接口/部署/迁移文档见 [server/docs/](server/docs/README.md)
- 插件功能与发布说明见 [README.md](README.md)
