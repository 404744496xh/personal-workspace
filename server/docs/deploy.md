# 部署

## 依赖

- Python 3.12 + [uv](https://docs.astral.sh/uv/)
- PostgreSQL 15+（生产建议 PostgreSQL 18）
- 对象存储：MinIO（自托管）或任意 S3 兼容服务（如阿里云 OSS）
- Node.js 20+（仅构建前端 / MCP / 生成项目 Wiki 时需要）
- nginx 反向代理（推荐）

## 准备

```bash
cd server
uv sync
cp .env.example .env
```

创建数据库（示例）：

```bash
createdb -U postgres workspace
```

## 环境变量

| 变量 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `DATABASE_URL` | 是 | 本地 PG | `postgresql+asyncpg://user:pass@host:5432/workspace` |
| `WORKSPACE_TOKEN` | 否 | 空 | 兼容旧单令牌；留空则只能账号登录 |
| `WORKSPACE_OWNER` | 否 | `xiahan` | 旧令牌对应的用户名 |
| `WORKSPACE_REGISTRATION` | 否 | `true` | 是否开放注册；公网建议 `false` |
| `WORKSPACE_DATA_DIR` | 否 | `./data` | 本地回退附件、旧图片、备份、Wiki 临时目录、本地 Skill |
| `STORAGE_BACKEND` | 否 | `local` | `local` 本地磁盘；`s3` 使用 MinIO / 阿里云 OSS |
| `S3_ENDPOINT` | `s3` 时必填 | 空 | 服务端访问地址，如 `http://127.0.0.1:9000` 或 `https://oss-cn-xxx.aliyuncs.com` |
| `S3_PUBLIC_ENDPOINT` | 否 | 复用 `S3_ENDPOINT` | 浏览器可达地址，用于拼预签名直传 / 下载 URL |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | `s3` 时必填 | 空 | 对象存储访问密钥 |
| `S3_BUCKET` | 否 | `personal-workspace` | bucket 名，启动时不存在自动创建（云端建议提前建好并配 CORS） |
| `S3_REGION` | 否 | `us-east-1` | 区域；阿里云 OSS 按实际地域填写 |
| `S3_FORCE_PATH_STYLE` | 否 | `true` | MinIO 用路径风格；OSS 通常设 `false` |
| `S3_PRESIGN_EXPIRES` | 否 | `900` | 预签名 URL 与上传完成令牌有效期（秒） |
| `UPLOAD_SIGNING_KEY` | 否 | 回落 `WORKSPACE_TOKEN` | 预签名上传完成令牌 HMAC 密钥；生产应单独设置 |
| `PUBLIC_BASE_URL` | 否 | 空 | 对外根地址；留空用相对路径 |
| `AI_BASE_URL` / `AI_MODEL` / `AI_API_KEY` | 否 | 空 | OpenAI 兼容接口；页面设置可覆盖 |
| `AI_TIMEOUT_SECONDS` | 否 | `120` | AI 请求超时 |
| `AUTO_REPORT_ENABLED` | 否 | `true` | 自动报告 / 自动备份调度开关 |
| `WORKER_ENABLED` | 否 | `true` | 单机内嵌异步 worker；多实例时设 `false` |
| `WORKER_POLL_SECONDS` | 否 | `1.0` | worker 空闲轮询间隔 |
| `BUILTIN_SKILLS_ENABLED` | 否 | `true` | `repo-wiki` / `archify` 对所有账号只读可见 |
| `BUILTIN_SKILLS_DIR` | 否 | 仓库 `skills/` | 内置技能源目录；archify 另用 `ARCHIFY_DIR` |
| `LOCAL_GIT_ENABLED` | 否 | `true` | 允许从项目本地仓库路径执行 git 同步 |
| `GIT_BINARY` / `GIT_EXECUTABLE` / `NODE_BINARY` | 否 | 自动探测 | 外部命令路径；服务进程 PATH 缺少安装目录时还会尝试 Windows 注册表 PATH 与常见安装位置 |
| `ARCHIFY_DIR` | 否 | 自动探测 | 项目 Wiki 生成依赖的 archify 技能目录 |
| `WIKI_MAX_DOMAINS` | 否 | `8` | 单次 Wiki 生成最多业务域数 |
| `WIKI_REPO_EVIDENCE` | 否 | `false` | archify 仓库证据校验开关（3.2.0 Windows 兼容默认关闭） |

密钥只放环境变量或 `.env`，不要提交到仓库。

## 初始化与启动

```bash
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

**调度器只负责到点入队**：自动报告 / 自动备份写入 `workspace_jobs`，入队时用 PostgreSQL advisory lock 串行化，多实例不会重复。
项目 Wiki 生成和调度任务都由 worker 执行，不依赖进程内存。

## 异步任务与多实例

- `WORKER_ENABLED=true`（默认）：应用进程内跑一个 worker，单机部署开箱即用。
- 多实例 / 多 worker 部署：应用设 `WORKER_ENABLED=false`，任务消费者单独跑：

```bash
uv run python -m app.worker           # 常驻
uv run python -m app.worker --once    # 处理一个任务后退出，适合 cron / 调试
```

任务表是 `workspace_jobs`，worker 用 `FOR UPDATE SKIP LOCKED` 抢占，带心跳、超时回收和指数退避重试。
自动报告和自动备份也走同一个队列：调度器只负责入队，任务按周期 / 日期做幂等 subject，`max_attempts=1`，失败不重试。
多实例同时运行调度器是安全的（advisory lock + 幂等入队）。

## 对象存储（MinIO / 阿里云 OSS）

本机开发可直接运行仓库脚本（Windows）：

```cmd
server\scripts\minio.cmd
```

默认 S3 API `http://127.0.0.1:9000`，控制台 `http://127.0.0.1:9001`，本地开发账号 `minioadmin` / `minioadmin123`，数据在 `data\minio`。
`.env` 里设置 `STORAGE_BACKEND=s3` 和 `S3_*` 即可；启动时若 bucket 不存在会自动创建。

预签名直传是浏览器直接 PUT 到 `S3_PUBLIC_ENDPOINT`，对象存储需允许工作台域名的 CORS（方法 PUT / GET，请求头 Content-Type）。
局域网 / 反向代理部署时把 `S3_PUBLIC_ENDPOINT` 填成浏览器能访问的地址（HTTPS 页面下不能填 HTTP 地址）。

阿里云 OSS 兼容 S3：配置 endpoint（`https://oss-cn-xxx.aliyuncs.com`）、AccessKey、bucket、region，`S3_FORCE_PATH_STYLE=false`；
bucket 建议提前在控制台建好并配置 CORS。切换只改环境变量，数据库里的 `storage_key` 不变。

本地已有「新附件」文件（`data/attachments/`）要同步到对象存储：

```bash
uv run python scripts/migrate_attachments_to_s3.py --dry-run
uv run python scripts/migrate_attachments_to_s3.py
```

历史 `data/uploads/` 文件仍在本地兼容路由读取，可用 `scripts/migrate_uploads.py` 回填元数据。

## 指标与日志

`GET /metrics` 返回 Prometheus 文本格式，需要管理员身份（Cookie 或管理员 PAT）。指标是进程内计数，重启归零；多实例时应改用集中采集。
每个响应带 `X-Request-ID`，客户端传入合法值会透传，否则服务端生成；排障日志中可关联。

## systemd

```ini
[Unit]
Description=personal-workspace
After=network.target postgresql.service

[Service]
Type=simple
WorkingDirectory=/opt/personal-workspace/server
EnvironmentFile=/opt/personal-workspace/server/.env
ExecStart=/root/.local/bin/uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

多实例时再加一个 worker unit，`ExecStart=/root/.local/bin/uv run python -m app.worker`，应用侧 `WORKER_ENABLED=false`。

## nginx

```nginx
server {
    listen 443 ssl;
    server_name workbench.example.com;

    client_max_body_size 512m;   # 备份导入

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;  # AI 报告 / Wiki 生成
    }
}
```

`/workspace` 的静态资源由应用自己托管（`/plugins/personal-workspace/assets/` 对应的构建产物路径由 `pages.py` 决定），nginx 不需要额外配置；
`/attachments/{id}` 由应用鉴权后返回本地文件或 302 到对象存储预签名 URL，`/uploads/{name}` 为历史兼容路由。

## 资源

- 内存：应用常驻约 150–200MB；Argon2 登录校验瞬时占用较高，2 核 CPU 一般足够。
- 磁盘：本地回退附件、历史 `uploads/` 与备份占主要空间；使用对象存储时磁盘只保留元数据、备份与 Wiki 临时文件。
- 网络：预签名直传时浏览器直接访问对象存储，不经过应用服务器。

## 备份与恢复

- 应用内：`GET /api/v1/backup` 导出 zip；`POST /api/v1/backup?replace=true` 恢复；服务器端快照接口支持手动 / 自动 / 恢复前备份（`/api/v1/backup/snapshots`）。
- 数据库：常规 `pg_dump workspace`。
- 本地文件：备份 `WORKSPACE_DATA_DIR`（至少包含 `backups/`、历史 `uploads/`；若 `STORAGE_BACKEND=local` 还包含 `attachments/`）。
- 对象存储：bucket 开启版本控制或按需同步备份。

恢复顺序：先恢复数据库，再把本地目录放回原位置，确认对象存储中的附件 key 可用，最后重启服务。

## 健康检查与日志

- `GET /healthz` 返回 `{"status":"ok"}`；数据库不可用时返回 503 `{"status":"degraded"}`，建议加到监控。
- 日志走 uvicorn 标准输出，交给 systemd/journal 或容器日志轮转。

## 上线检查清单

- [ ] `WORKSPACE_REGISTRATION` 按使用范围设置
- [ ] `WORKSPACE_TOKEN` 已换成正式值或删除
- [ ] `UPLOAD_SIGNING_KEY` 已单独设置（不要依赖回落值）
- [ ] `STORAGE_BACKEND=s3` 时已配置 `S3_*`，并验证 CORS 与 `S3_PUBLIC_ENDPOINT` 浏览器可达
- [ ] 数据库和 `WORKSPACE_DATA_DIR` 有备份策略
- [ ] `alembic upgrade head` 已执行
- [ ] 单机 `--workers 1`；多实例改用独立 worker 并将 `WORKER_ENABLED=false`
- [ ] HTTPS 生效（Cookie 的 `Secure` 依赖它）
- [ ] 已在 `/admin` 确认系统状态、用户与调用日志正常
