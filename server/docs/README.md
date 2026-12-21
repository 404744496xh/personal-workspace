# 文档索引

个人工作台后端的开发与运维文档。仓库根 [README.md](../../README.md) 讲定位、功能和快速开始，这里展开设计、接口与部署细节。

| 文档 | 内容 |
|---|---|
| [architecture.md](architecture.md) | 分层、模块职责、数据模型、异步任务、对象存储、RAG 与关键决策 |
| [api.md](api.md) | `/api/v1`、`/workspace/api`、管理后台接口清单、字段约定与示例；交互式 Swagger 文档见服务 `/docs` |
| [auth.md](auth.md) | 注册登录、会话、令牌、角色与用户隔离 |
| [deploy.md](deploy.md) | 环境变量、PostgreSQL、对象存储、worker、systemd / nginx、备份与检查清单 |

## 阅读顺序

- 新接手：先看 `architecture.md` 的目录树、请求链路和数据模型，再按 `api.md` 查接口，最后按 `deploy.md` 起服务。
- 准备上线：`deploy.md` → `auth.md` 的安全边界与已知风险 → 上线检查清单。

## 文档约定

- 文档与代码同步更新；接口变化时先改 `api.md` 再改代码；路由的 `summary` / docstring 与 Schema 字段 `description` 同步维护（由 `app/core/openapi.py` 汇总到 `/docs`）。
- 示例请求 / 响应可直接复制到 curl 或 `/docs` 验证。
- 未实现或未验证的内容明确标注「未实现」「待验证」，不写成既成事实。
