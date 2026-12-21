# personal-workspace MCP

把个人工作台暴露成本地 MCP 服务的 TypeScript 实现，供 Qoder、Claude Desktop、Cursor、Claude Code 等支持 stdio 的 AI 客户端调用。

- 传输：stdio（本机进程，不开放公网端口）
- 认证：个人访问令牌（`pat_...`），通过 `Authorization: Bearer` 调用 `${WORKSPACE_BASE_URL}/api/v1/*`
- 范围：读写（不提供删除工具）
- 依赖：Node.js ≥ 20

## 准备

1. 在工作台创建账号并登录（`/register` 第一个用户是管理员）。
2. 浏览器进入「设置 → 账号 → MCP / API 令牌」→ 生成，复制只显示一次的 `pat_...`。
3. 令牌存到本机文件（例如 `mcp/.token`，已被忽略），或直接写进客户端配置的 `env`。不要把令牌提交到仓库或贴进聊天。
4. 构建 MCP：

```bash
cd mcp
npm install
npm run build
```

## 环境变量

| 变量 | 说明 |
|---|---|
| `WORKSPACE_BASE_URL` | 工作台后端根地址，不带末尾斜杠；本地可用 `http://127.0.0.1:8000` 或实际端口 |
| `WORKSPACE_TOKEN_FILE` | 保存 `pat_...` 的本地文件路径（自动去掉首尾空白），推荐 |
| `WORKSPACE_TOKEN` | 直接提供令牌，二选一；不要写进代码 |

服务只主动连接 `WORKSPACE_BASE_URL`，不接受来自网络的入站连接。

## 客户端配置

公共参数：

- 命令：`node`（或本机 Node 绝对路径，Windows 下写 `D:\\path\\to\\node.exe`）
- 参数：`D:\Projects\halo\plugins\personal-workspace\mcp\dist\index.js`（按实际仓库路径替换）
- 环境变量见上

### Qoder Desktop

「设置 → MCP / 连接器」新增自定义 **stdio** 服务器（名称 `personal-workspace`），填命令、参数和环境变量。保存后工具列表应能看到 `list_todos` 等 31 个工具。

### Claude Desktop

编辑 `%APPDATA%\Claude\claude_desktop_config.json`，合并：

```json
{
  "mcpServers": {
    "personal-workspace": {
      "command": "node",
      "args": ["D:\\Projects\\halo\\plugins\\personal-workspace\\mcp\\dist\\index.js"],
      "env": {
        "WORKSPACE_BASE_URL": "http://127.0.0.1:8000",
        "WORKSPACE_TOKEN_FILE": "D:\\Projects\\halo\\plugins\\personal-workspace\\mcp\\.token"
      }
    }
  }
}
```

完全退出并重启 Claude Desktop。

### Cursor

Settings → Tools & MCP → Add Custom MCP，或写入全局 `%USERPROFILE%\.cursor\mcp.json` / 项目 `.cursor/mcp.json`，内容同上。

### Claude Code（CLI）

```bat
claude mcp add personal-workspace ^
  -e WORKSPACE_BASE_URL=http://127.0.0.1:8000 ^
  -e WORKSPACE_TOKEN_FILE=D:\Projects\halo\plugins\personal-workspace\mcp\.token ^
  -- node "D:\Projects\halo\plugins\personal-workspace\mcp\dist\index.js"
```

具体参数以 `claude mcp add --help` 为准。

### VS Code / GitHub Copilot

在 `.vscode/mcp.json` 里用 `servers` 键，条目加 `"type": "stdio"`：

```json
{
  "servers": {
    "personal-workspace": {
      "type": "stdio",
      "command": "node",
      "args": ["D:\\Projects\\halo\\plugins\\personal-workspace\\mcp\\dist\\index.js"],
      "env": {
        "WORKSPACE_BASE_URL": "http://127.0.0.1:8000",
        "WORKSPACE_TOKEN_FILE": "D:\\Projects\\halo\\plugins\\personal-workspace\\mcp\\.token"
      }
    }
  }
}
```

### 其他客户端与远程 MCP

Cherry Studio、ChatWise、Open WebUI 等支持 stdio 的客户端按上面方式配置即可，多个客户端可共用同一个 `.token` 文件。

ChatGPT 网页版、Claude 网页版、手机 AI 等无法启动本机进程，不能直接安装本地 stdio MCP；需要把工具部署成远程 MCP（URL + 令牌）。当前版本未包含远程 MCP 入口，可先用本仓库的后端 API 自行封装。

## 使用示例

配置完成后直接用自然语言对话，AI 会自动选择工具：

- 「列出所有未完成的高优先级待办」
- 「给项目‘个人工作台’的‘前端’模块加一条待办：首页改版，截止 11 月 25 日」
- 「把‘首页改版’标记完成」「把它改成不用处理」
- 「把这条待办移到项目 A 的模块 B」
- 「搜索和‘培训’有关的文档」「读一下文档 xxx 的全文」
- 「建一篇文档，关联项目 A 的模块 B」
- 「把项目 A 的状态改成测试中」
- 「列出项目 A 的 API 请求」「把请求‘查询用户’发到测试环境」
- 「新建一个 API 请求，关联项目 A，URL 用 `{{baseUrl}}/users`」
- 「列出项目 A 的架构页，保存一页总览」「问一下工作台里关于附件存储的笔记怎么说」

没有删除工具；删除仍需回工作台页面操作。

## 工具

| 工具 | 作用 |
|---|---|
| `list_todos` | 查询待办；`status` 默认 `OPEN`，可按关键词、优先级、项目、模块过滤 |
| `get_todo` | 按 `name` 读取完整待办（含详情与项目状态快照） |
| `create_todo` | 记录**已完成**待办；强制 `completed=true`，自动写 `source=AGENT`，同项目内查重（相同拒绝、相似提示确认） |
| `update_todo` | 更新待办；可完成、不用处理、置顶、移动项目 / 模块 |
| `list_projects` | 列出项目、模块、项目状态与环境 URL（含环境变量） |
| `create_project` | 新建项目（状态默认 `NOT_STARTED`）；自动写 `source=AGENT`，按标题去重；环境可带变量 |
| `update_project` | 改标题、模块、状态、备注、环境 URL 与变量、标签 |
| `rename_project_module` | 重命名模块，并同步该项目待办的模块名 |
| `list_notes` | 按关键词搜索文档摘要 |
| `get_note` | 读取文档 Markdown 全文 |
| `create_note` | 新建文档，可关联项目、模块与待办 |
| `update_note` | 更新文档内容、摘要、标签与关联 |
| `list_diagrams` | 查询 Excalidraw 图摘要；可按关键词、项目、模块、关联待办过滤 |
| `get_diagram` | 按 `name` 读取图与完整 Excalidraw `scene` |
| `create_diagram` | 新建图，可关联项目、模块与待办，`scene` 可省略 |
| `update_diagram` | 局部更新标题、`scene`、项目、模块与关联待办 |
| `list_api_requests` | 列出按项目保存的 API 请求摘要（方法、URL、项目、分组、环境、来源）；支持关键词、项目与分组过滤 |
| `get_api_request` | 按 name 或标题读取完整 API 请求（参数、请求头、Body、FormData 字段与认证配置） |
| `create_api_request` | 新建 API 请求；支持分组、环境、表单字段与 Bearer / Basic / API Key / 跟随环境认证 |
| `update_api_request` | 局部更新 API 请求；数组字段整体替换，auth 部分字段与现有认证合并，`project=null` 解除关联 |
| `send_api_request` | 发送已保存请求：按项目环境解析 `{{baseUrl}}` / `{{变量}}`，支持跟随环境默认鉴权、环境自动登录/刷新 Token 与 401 重试，可临时覆盖环境；结果写入发送历史 |
| `list_api_history` | 查询最近发送历史（状态码、耗时、错误），可按关键词与项目过滤 |
| `list_commands` | 列出快捷命令 |
| `search` | 全局搜索项目、待办、文档、图、API 请求、命令 |
| `list_skills` | 列出技能包；可按关键词、项目过滤 |
| `get_skill` | 按 name / slug / 标题读取 SKILL.md 与文件清单；`file` 读单个文件全文，`includeFiles=true` 才返回全部文件内容（大技能包别开） |
| `list_project_skills` | 列出某个项目关联的技能 |
| `get_project_agents` | 读取某个项目的 AGENTS.md |
| `list_wiki_pages` | 列出项目的 Wiki 页面（总览 / 模块 / 流程），不含 HTML |
| `save_wiki_page` | 按 slug 覆盖保存一页 archify HTML |
| `delete_wiki_page` | 删除项目的一页架构图 |

约定：

- 项目参数可以传 `name`（UUID）或项目标题；标题重名会要求改用 `name`。
- 待办 / 文档 / 图写入时，若模块不存在会自动加入项目（最多 20 个模块）。
- 未分类内容不能设置模块。
- 待办创建时记录项目当前状态快照（`projectStatus`）；项目状态后续推进不会回改旧待办。
- 项目的 `environments[].variables` 用于 API 请求变量替换；`environments[].auth` 可配置该环境的默认鉴权（`none/bearer/basic/apiKey`）与 `autoLogin`（Bearer 自动登录/刷新配置）。`auth.type=environment` 的请求会跟随所选环境鉴权；`send_api_request` 会用请求保存的环境（或 `environment` 参数临时覆盖，或第一个有 URL 的环境）解析 `{{baseUrl}}` 与 `{{变量}}`，再应用认证配置。
- 环境开启自动登录时，MCP 在进程内缓存每个项目环境的 Token（配置变化自动失效），过期先刷新、失败再登录；业务请求返回 401 时刷新/重新登录并重试一次。登录 / 刷新调用 `/apis/send` 时带 `skipHistory=true`，不写入历史。
- `send_api_request` 只能发送 FormData 文本字段；请求含启用的文件字段时会报错并提示回网页端选择文件。文本响应返回 `body`，二进制响应只返回 `binary=true` 与 `bodyBase64Bytes`（不返回 base64 正文）。
- 没有删除类工具；需要删除请回工作台页面操作。

## Agent 自动记录

`create_todo` / `create_project` 是给 AI Agent 记录工作用的，写入的数据会带 `source=AGENT`，工作台里显示「Agent 记录 / Agent 创建」徽标。

- **只记完成**：`create_todo` 的 `completed` 必须为 `true`，未完成的工作不要写入工作台。
- **自动去重**：`create_todo` 会在同项目内按标题比对（忽略空格与标点）。标题相同直接拒绝；标题相似（字符二元组 Dice ≥ 0.5）会列出最多 3 条疑似待办要求确认。两种情况都是先用 `update_todo` 补充已有待办；确认是不同工作再传 `allowDuplicate=true` 新建。`create_project` 仍按标题相同去重。
- **项目对应**：通常把当前仓库根目录名作为项目标题；没有该项目时先 `create_project`。
- **记录粒度**：一个交付批次记一条，标题写“业务上做成了什么”，`detail` 用两行短句写业务变化和验证结果；不写提交状态，技术细节放关联文档。

## 本地验证

服务已启动时：

```bash
cd mcp
npm run build
npm test
WORKSPACE_BASE_URL=http://127.0.0.1:8000 WORKSPACE_TOKEN_FILE=./.token npm run smoke
```

冒烟脚本会创建临时项目、待办和文档并清理，验证模块自动补充、项目状态快照、搜索等行为。不要直接对生产数据运行。

## 排错

- **客户端提示启动失败 / 工具列表为空**：确认 `dist/index.js` 存在（先 `npm run build`），`command` 指向的 `node` 正确，Node ≥ 20。
- **提示缺少令牌**：`.token` 不存在、为空，或 `WORKSPACE_TOKEN_FILE` 路径写错；也可以改用 `WORKSPACE_TOKEN`。
- **401 / 403**：令牌已撤销，或账号被停用；用当前账号重新生成令牌。
- **改了配置没生效**：重启客户端；查看客户端 MCP 日志，正常会看到 `personal-workspace-mcp ready: <base>`（不含令牌）。
- **连接失败**：确认 `WORKSPACE_BASE_URL` 指向正在运行的后端，且路径前缀为 `/api/v1`（由 MCP 自动拼接）。

## 安全边界

- 令牌等同于工作台账号权限：只放在本机文件或客户端配置里，泄露后立即在工作台「设置 → 账号 → MCP / API 令牌」撤销。
- 没有删除工具；`update_todo` / `update_project` 仍可改变数据，AI 执行前应确认内容。
- 服务只主动连接 `WORKSPACE_BASE_URL`，不接受来自网络的入站连接。
