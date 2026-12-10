# 文档索引

独立服务工作台的开发文档。README 讲「怎么跑起来」，这里讲「为什么这么设计、接口长什么样、怎么上线和迁移」。

| 文档 | 内容 |
|---|---|
| [architecture.md](architecture.md) | 分层、模块职责、数据模型与关键决策 |
| [api.md](api.md) | HTTP 接口清单、字段约定与请求示例 |
| [auth.md](auth.md) | 注册登录、会话、令牌、用户隔离 |
| [deploy.md](deploy.md) | 环境变量、PostgreSQL、systemd/nginx、备份 |
| [migration.md](migration.md) | 从 Halo 插件数据迁移到独立库 |

## 一句话定位

把 Halo 插件里的待办、项目、文档、快捷命令、Skill 和报告能力拆成独立 FastAPI 服务；前端复用插件那份 Vue 构建产物，API 路径与字段保持完全一致，所以前端和 MCP 只需要改 base URL。

## 阅读顺序

新接手：先看 `architecture.md` 的目录树和请求链路，再看 `api.md` 的接口表，最后按 `deploy.md` 起服务。

准备上线：`deploy.md` → `auth.md` 的安全边界 → `migration.md` 的切换步骤。

## 文档约定

- 文档与代码同步更新，接口有变时先改 `api.md` 再改代码
- 示例请求/响应可以直接复制到 curl 或 `/docs` 里验证
- 不确定或未实现的内容明确标注「未实现」，不写成既成事实
