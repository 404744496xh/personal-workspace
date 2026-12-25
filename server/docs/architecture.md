# 架构

## 定位

个人工作台是一个**模块化单体**服务：后端提供 `/api/v1` 业务接口、`/workspace/api` 页面网关、静态页面与异步任务 worker；前端 Vue SPA 与 TypeScript MCP 都只调用这套 HTTP API，不直连数据库。多用户数据通过业务表 `owner` 做行级隔离。

```text
Vue 3 SPA ──┐
MCP (stdio) ┼──> FastAPI ──> PostgreSQL（业务数据 / 设置 / 附件元数据 / 任务队列）
Agent / 脚本 ┘        ├──> S3 兼容对象存储（MinIO / 阿里云 OSS）
                      ├──> data/uploads（历史图片兼容）
                      ├──> 内嵌或独立 worker（workspace_jobs）
                      └──> OpenAI 兼容接口（报告 / 导入 / 摘要 / Wiki / RAG 回答）
```

## 分层与目录

```text
main.py                   应用装配：中间件、路由、静态资源、生命周期、/healthz、/metrics
router.py                 路由装配：/api/v1 业务路由 + /workspace/api 页面网关
worker.py                 独立异步任务 worker 入口（python -m app.worker）
models.py                 汇总导入全部 SQLAlchemy 模型，供 Alembic 与建表注册
pages.py                  登录 / 注册 / 工作台 HTML 外壳与静态资源

core/                     基础设施
  config.py               pydantic-settings，全部配置来自环境变量
  db.py                   engine / session / Base
  deps.py                 当前身份与附件存储依赖
  errors.py               统一错误响应
  storage.py              本地文件存储
  object_store.py         S3 兼容对象存储、本地存储与混合回退
  upload_token.py         预签名上传完成令牌（HMAC）
  audit.py / metrics.py   调用日志（内存 + JSONL 落盘）与指标（进程内）
  server_settings.py      服务级设置（注册开关等）的 JSON 持久化
  ai.py                   OpenAI 兼容对话客户端
  schemas.py              对外模型基类（camelCase alias）与统一错误响应模型
  openapi.py              OpenAPI / Swagger 文档增强（应用说明、标签、统一错误响应与鉴权）

shared/                   跨模块通用工具（text.py）

modules/<域>/             每个功能域自包含
  <域>/router.py          路由：参数校验、响应组装
  <域>/service.py         业务逻辑：事务、级联、外部调用
  <域>/models.py          SQLAlchemy 模型
  <域>/schemas.py         Pydantic 模型（对外 camelCase）
  <域>/views.py           模型 → 响应模型转换
  业务域:
    auth/ projects/ todos/ notes/ diagrams/ commands/ apis/ skills/ wiki/
    reports/ rag/ attachments/ backup/ jobs/ search/ changes/ settings/ admin/（admin 内含 page.py 与 static/ 后台资源）
migrations/               Alembic 迁移
tests/                    按域分子目录；跨模块集成用例留在 tests/ 根目录
```

规则：

- 路由层不写 SQL，业务逻辑放同模块的 `service.py`。
- 每个模块的 `views.py` 负责模型 → 响应模型；跨模块使用响应转换时从目标模块显式导入。
- AI 调用统一走 `core/ai.py`，配置优先取用户设置，其次环境变量。
- 新增模型后要在 `app/models.py` 里导入注册；测试按域放在 `tests/<域>/`，跨模块集成用例留在 `tests/` 根目录。
- 附件 URL `/attachments/{id}` 与历史 `/uploads/{name}` 不带 `/api/v1` 前缀，单独挂在根路径，便于笔记正文直接引用。

## 请求链路

以「创建一个待办」为例：

1. `request_context` 中间件生成或透传合法 `X-Request-ID`，记录耗时、指标并回写响应头；`audit_requests` 对 `/api/`、`/workspace/api`、`/admin/api` 记录调用日志。
2. `core/deps.py` 的 `current_identity` 解析登录 Cookie、Bearer `pat_` 令牌或兼容单令牌，得到用户名和角色。
3. `modules/todos/router.py` 校验请求体（Pydantic），调用 `modules/todos/service.py` 的 `create_todo`。
4. 服务层查项目、校验模块归属、写入、追加变更日志。
5. `modules/todos/views.py` 的 `todo_view` 转成 camelCase 响应。

所有业务查询都带 `owner == 当前用户名`；跨用户读取返回 404，不区分「不存在」和「不是你的」。

## 数据模型

业务表（owner 均为用户名）：

| 表 | 说明 | 关键字段 |
|---|---|---|
| `workspace_projects` | 项目 | modules/environments/tags/status_history/repos 用 JSON；environments 默认开发 / 测试 / 生产环境，每项含 `{name,url,variables,auth}`（auth 含环境默认鉴权与自动登录配置） |
| `workspace_todos` | 待办 | project_status 创建时冻结；series_id 串联重复任务 |
| `workspace_notes` | 文档 | content 为 Markdown；todos 存关联待办 name |
| `workspace_diagrams` | 图 | scene 存 Excalidraw JSON；todos 存关联待办 name |
| `workspace_commands` | 快捷命令 | project 引用项目 name |
| `workspace_api_requests` | API 调试请求 | project 引用项目 name；group_name 同项目分组；environment 记录所选项目环境；source/source_key 标记 Swagger 导入用于同步；source_order 保存 Swagger 文档顺序（从 0 开始，手动创建为空）；params/headers/form_fields/auth 为 JSON（auth.type 可为进一步跟随环境的 `environment`）；body_type 区分 none/json/text/form-data |
| `workspace_api_history` | API 发送历史 | 记录请求快照 snapshot 与结果状态码 / 耗时 / 大小 / error；每个 owner 只保留最近 100 条 |
| `workspace_skills` | Skill | files 存整包内容；slug 按用户唯一；不含内置技能 |
| `workspace_attachments` | 附件 | storage_key + filename/content_type/size/sha256/text/text_status；内容寻址，同 owner 相同内容去重 |
| `workspace_chunks` | RAG 检索块 | source_type/source_id/chunk_index + content/token_count；按来源重建 |
| `workspace_project_agents` | 项目 AGENTS.md | (owner, project) 唯一 |
| `workspace_project_git` | 项目 Git 历史 | (owner, project) 唯一；commits 为 JSON |
| `workspace_project_wiki` | 项目 Wiki 页面 | (owner, project, slug) 唯一；revision 记录生成时的仓库提交 |
| `workspace_project_wiki_state` | Wiki 生成规划状态 | (owner, project, repo) 唯一；存 revision 与 inventory JSON，用于变更检测与增量更新 |
| `workspace_backups` | 备份快照元数据 | ZIP 文件存 `data/backups/`；kind 区分手动 / 自动 / 恢复前 |
| `workspace_admin_audit` | 管理后台审计 | category 区分管理员操作 / 登录失败；detail 存变更详情 |
| `workspace_jobs` | 异步任务 | 状态、payload/result/progress、attempts、locked_until；worker 用 SKIP LOCKED 抢占 |
| `workspace_sync_log` | 变更日志 | seq 单调递增，保留 2000 条 |

支撑表：

| 表 | 说明 |
|---|---|
| `workspace_users` | 账号，username 不可改，同时作为 owner；avatar 存预设 SVG data URL 或本人图片附件 URL |
| `workspace_sessions` | 登录会话，只存 token 的 sha256 |
| `workspace_api_tokens` | MCP / 脚本令牌，可吊销，只存 sha256 |
| `workspace_settings` | 每用户一份 JSON 设置（AI 模型、快捷键、报告模板、自动报告 / 备份等） |
| `workspace_note_templates` | 每用户一份文档模板列表 |

## 关键流程

### 附件对象存储

- `STORAGE_BACKEND=s3` 时，新附件 key 为 `attachments/<owner 摘要>/<sha 前两位>/<sha><扩展名>`，由 S3 兼容服务（MinIO / 阿里云 OSS）保存；`STORAGE_BACKEND=local` 时落本地 `data/attachments/`。
- 预签名上传：`POST /attachments/presign` 先查同 owner 是否已有相同 SHA-256，有则直接返回 `mode=existing`；否则根据后端能力返回：
  - `mode=direct`：返回带短时有效期的 PUT URL、请求头和 HMAC 完成令牌；浏览器直接 PUT 对象存储 → `POST /attachments/complete` 用令牌换取元数据并校验对象大小与 SHA-256；
  - `mode=proxy`：本地后端不支持预签名，前端回退 `POST /attachments` 走服务端代理上传。
- 读取：`GET /attachments/{id}` 按 owner 鉴权；本地文件直接返回，S3 对象 302 到短时预签名 URL。
- 混合回退：历史 `data/uploads/` 与旧附件仍可在本地读取；`scripts/migrate_uploads.py` 回填历史元数据，`scripts/migrate_attachments_to_s3.py` 把本地新附件同步到对象存储。
- 文本类上传时抽取 `text`；PDF / Office 标 `pending`，图片标 `unsupported`，供后续解析器增量建索引。

### 异步任务与多实例

- `workspace_jobs` 是唯一任务队列：状态 `queued → running → done / failed`，记录 payload、result、progress、attempts、`locked_until`。
- worker 用 `SELECT ... FOR UPDATE SKIP LOCKED` 抢占，定期心跳续期 `locked_until`；进程异常退出留下的过期锁由 `recover_stale` 回收；可重试任务按指数退避重试，达到上限标记失败。
- 入队按 subject 幂等：同一 owner、kind、subject 的活跃任务或全量历史任务不会重复创建（`dedupe_scope`）。
- 单机默认 `WORKER_ENABLED=true` 在应用进程内启动 worker；多实例部署时关闭内嵌 worker，单独运行 `python -m app.worker`。
- APScheduler 每分钟执行 `tick`，只负责检查每个用户的自动报告 / 自动备份配置并入队，不直接执行任务。`tick` 使用 PostgreSQL 会话级 advisory lock 串行化（SQLite 测试环境直接放行），入队 subject 按周期 / 日期幂等，因此多实例同时跑调度器不会重复生成。
- 自动报告每人每天只生成一种（周报优先于月报、月报优先于年报）；月报日期可设为当月最后一个工作日（`-1`，按周一至周五计算，不含法定节假日）。自动任务 `max_attempts=1`，失败不反复重试。
- 项目 Wiki 生成走同一个队列（`wiki.generate`），失败按任务策略重试；任务进度与结果由 `/projects/{project}/wiki/jobs/{job_id}` 查询。

### RAG

- 笔记保存、文本类附件上传时自动切块写入 `workspace_chunks`（按来源先删后建）；旧数据用 `POST /rag/reindex` 重建。
- 当前检索用纯 Python BM25，中文按字符 bigram 切词，不依赖 pgvector 或额外服务；暂不暴露问答接口，后续做问答或 agent 时直接复用检索层。
- 分块表与 `/rag/*` 接口和检索实现解耦，后续接 embedding + pgvector / rerank / RRF 时替换 `modules/rag/service.py` 的检索实现即可。

### 内置技能

- `repo-wiki`（仓库 `skills/` 目录）与 `archify` 由 `modules/skills/builtin.py` 从磁盘读取，对所有账号只读可见。
- 不落库、不按用户复制；同 slug 的用户副本被内置版本覆盖展示；备份不导出内置技能；PUT / DELETE 返回 `400 BUILTIN_SKILL`。
- 找不到源目录时静默跳过；`BUILTIN_SKILLS_ENABLED=false` 可整体关闭。

## 关键决策

1. **owner 用用户名而不是用户 id**
   业务表直接存用户名，省掉一层映射；代价是用户名注册后不可修改，且表间没有数据库外键，完整性靠服务层保证。

2. **列表字段用 JSON 列**
   项目标签 / 链接 / 状态历史 / 仓库等数据量小、整体读写，拆表收益低。

3. **camelCase 只出现在边界**
   内部 Python 全 snake_case，Pydantic alias 负责转换，对外字段稳定，前端与 MCP 不需要感知后端命名变化。

4. **API 前缀 `/api/v1`**
   业务接口统一在 `/api/v1`，页面长请求 / 页面网关在 `/workspace/api`（跟随登录 Cookie），静态附件 URL 单独放根路径 `/attachments/{id}`、`/uploads/{name}`。

5. **变更日志只记待办 / 项目 / 文档**
   命令、Skill、设置不写日志；`/changes` 的 payload 为对应视图的 JSON，保留 2000 条并按 seq 增量拉取。

6. **定时任务入队，异步任务落库**
   APScheduler 只做时间触发；执行、重试、心跳与多实例抢占统一由 `workspace_jobs` + worker 负责。单机默认内嵌 worker，多实例改独立 worker。

7. **附件走 S3 兼容对象存储，本地磁盘保留回退**
   用 S3 协议统一 MinIO 与阿里云 OSS；内容寻址 key 不可变、可去重、可长期缓存；浏览器预签名直传避免大文件过应用进程，完成令牌保证元数据只能由发起者提交。历史 `uploads/` 保留兼容路由。

8. **RAG 先做 BM25，再接向量**
   纯 Python + 数据库即可跑通切块、引用与重建闭环，避免在个人规模下强依赖 pgvector；替换检索层不影响接口与分块结构。

## 已知边界

- `/attachments/{id}` 按 owner 鉴权；旧 `/uploads/{name}` 也要求登录，但未回填元数据的历史文件无法校验 owner，只靠文件名不可猜；运行 `scripts/migrate_uploads.py` 后按 owner 校验。
- 内置技能动态读取磁盘，不进入备份；部署时需要仓库 `skills/` 目录或设置 `BUILTIN_SKILLS_DIR`；archify 按 `ARCHIFY_DIR` 或常见路径探测。
- 没有邮件服务，忘记密码只能由管理员重置或改库。
- 调用日志在内存保留最近 1000 条并落盘到 `data_dir/logs/request-logs.jsonl`，重启后重新加载（多实例不共享）；`/metrics` 是进程内计数，长期观测需接 Prometheus / OpenTelemetry。
- 登录限速按「用户名 + IP」在进程内存计数，多实例下各自独立。
- PDF / Office 文本抽取为 `pending`，图片 OCR 未实现；embedding / pgvector / rerank 尚未接入。
- 交互式 AI 请求（报告生成、文档润色、AI 导入、Wiki 生成前的检查）是同步调用，长请求占用连接；耗时任务通过任务队列异步执行。
- 自动报告 / 自动备份依赖调度器进程运行；`AUTO_REPORT_ENABLED=false` 会同时关闭自动备份入队。
