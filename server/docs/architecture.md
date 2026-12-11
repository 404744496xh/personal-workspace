# 架构

## 定位

独立服务是 Halo 插件的等价实现，不是精简版。迁移期两边并存：
插件继续服务线上，独立服务在本地/新机器验证，切换时前端和 MCP 只改 base URL。

## 分层

```
main.py                   应用装配：路由、静态资源、生命周期、调度器
└─ api/                   路由层：参数校验、响应组装、鉴权依赖
   ├─ auth.py             注册/登录/令牌
   ├─ projects.py         项目（含项目 Agent 子路由）
   ├─ todos.py            待办
   ├─ notes.py            文档
   ├─ commands.py         快捷命令
   ├─ skills.py           Skill 包
   ├─ search.py           搜索
   ├─ changes.py          变更同步
   ├─ backup.py           备份导入导出
   ├─ images.py           图片上传
   ├─ pages_api.py        /workspace/api/* 页面接口（设置、报告、AI）
   ├─ halo_proxy.py       文章接口代理
   ├─ admin.py            管理后台接口（用户、日志、在线调用）
   └─ ...
   └─ deps.py             当前用户与存储依赖
services/                 业务层：事务、级联、外部调用
models/                   SQLAlchemy 模型
schemas/                  Pydantic 模型（对外 camelCase）
pages.py                  登录/注册/工作台 HTML 外壳
admin_page.py             管理后台 HTML（原生 JS，无构建）
```

规则：

- 路由层不写 SQL，业务逻辑放 `services/`
- `services/serializers.py` 负责模型 → 响应模型，`api/views.py` 只是兼容重导出
- AI 调用统一走 `services/ai.py`，配置优先取用户设置，其次环境变量

## 请求链路

以「创建一个待办」为例：

1. `deps.current_identity` 解析 Cookie 或 `Authorization: Bearer`，得到用户名
2. `todos.py` 校验请求体（Pydantic），调用 `services.todos.create_todo`
3. 服务层查项目、校验模块归属、写入、追加变更日志
4. `serializers.todo_view` 转成 camelCase 响应

所有业务查询都带 `owner == 当前用户名`；跨用户读取返回 404，不区分「不存在」和「不是你的」。

## 数据模型

业务表（owner 均为用户名）：

| 表 | 说明 | 关键字段 |
|---|---|---|
| `workspace_projects` | 项目 | modules/links/tags/status_history 用 JSON |
| `workspace_todos` | 待办 | project_status 创建时冻结；series_id 串联重复任务 |
| `workspace_notes` | 文档 | content 为 Markdown；todos 存关联待办 name |
| `workspace_commands` | 快捷命令 | project 引用项目 name |
| `workspace_skills` | Skill | files 存整包内容；slug 按用户唯一 |
| `workspace_project_agents` | 项目 AGENTS.md | (owner, project) 唯一 |
| `workspace_project_git` | 项目 Git 历史 | (owner, project) 唯一；commits 为 JSON |
| `workspace_sync_log` | 变更日志 | seq 单调递增，保留 2000 条 |

支撑表：

| 表 | 说明 |
|---|---|
| `workspace_users` | 账号，username 不可改，同时作为 owner |
| `workspace_sessions` | 登录会话，只存 token 的 sha256 |
| `workspace_api_tokens` | MCP/脚本令牌，可吊销 |
| `workspace_settings` | 每用户一份 JSON 设置 |
| `workspace_note_templates` | 每用户一份文档模板列表 |

## 关键决策

1. **owner 用用户名而不是用户 id**
   历史数据和 Halo 导入都按用户名对应，省掉一层映射；代价是用户名不可改。

2. **列表字段用 JSON 列**
   数据量小、只整体读写，拆表没有收益；也方便和插件导出格式对齐。

3. **camelCase 只出现在边界**
   内部 Python 全 snake_case，Pydantic alias 负责转换，保证前端和 MCP 现有代码不改。

4. **变更日志只记待办/项目/文档**
   与插件一致；命令、Skill、设置不写日志，`/changes` 的 payload 为对应视图的 JSON。

5. **定时任务单进程**
   APScheduler 跑在应用进程里，多 worker 会重复生成报告，部署固定 `--workers 1`。

6. **文件存储走本地目录**
   图片在 `data/uploads/`，备份和技能包按需临时生成；后续如果上对象存储，改 `services/storage.py` 一个入口。

## 已知边界

- `/uploads/` 是公开静态目录，文件按 UUID 命名但不校验 owner；多用户公网部署需要改成分目录或签名 URL
- 文章导入/关联仍依赖 Halo，通过 `HALO_BASE_URL` + `HALO_TOKEN` 代理，未配置时该功能报「不可用」
- 没有邮件服务，忘记密码只能改库或管理员重置
- 自动报告调度没有分布式锁，多实例部署会重复执行
- 调用日志只存在进程内存里，重启丢失、多实例不共享；需要长期审计时再落库
