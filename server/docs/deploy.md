# 部署

## 依赖

- Python 3.12 + [uv](https://docs.astral.sh/uv/)
- PostgreSQL（本地验证用 15，目标版本 18）
- nginx 反向代理（可选，但推荐）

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
| `WORKSPACE_DATA_DIR` | 否 | `./data` | 图片、技能包、备份目录 |
| `PUBLIC_BASE_URL` | 否 | 空 | 对外根地址；留空用相对路径 |
| `AI_BASE_URL` / `AI_MODEL` / `AI_API_KEY` | 否 | 空 | OpenAI 兼容接口；页面设置可覆盖 |
| `AI_TIMEOUT_SECONDS` | 否 | `80` | AI 请求超时 |
| `AUTO_REPORT_ENABLED` | 否 | `true` | 自动报告调度 |
| `HALO_BASE_URL` / `HALO_TOKEN` | 否 | 空 | 文章功能代理；未配置时文章相关功能报不可用 |

## 初始化与启动

```bash
uv run alembic upgrade head
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

**必须 `--workers 1`**：APScheduler 在进程内运行，多 worker 会重复生成报告；同时内存也吃紧。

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
        proxy_read_timeout 300s;  # AI 报告
    }
}
```

`/workspace` 的静态资源由应用自己托管（`/plugins/personal-workspace/assets/` 和 `/uploads/`），nginx 不需要额外配置。

## 资源

- 内存：应用常驻约 150–200MB；2C2G 机器如果同时跑 Halo 和 PostgreSQL 会触发 swap，建议 4G
- 磁盘：图片和备份占主要空间；`WORKSPACE_DATA_DIR` 建议单独挂载并纳入备份
- CPU：主要消耗在 Argon2 登录校验和 AI 请求等待，2 核足够

## 备份与恢复

- 应用内：`GET /backup` 导出 zip；`POST /backup?replace=true` 恢复
- 数据库：常规 `pg_dump workspace`
- 文件：备份 `WORKSPACE_DATA_DIR`

恢复顺序：先恢复数据库，再把 `data/uploads` 放回原位置，最后重启服务。

## 健康检查与日志

- `GET /healthz` 返回 `{"status":"ok"}`，建议加到监控
- 日志走 uvicorn 标准输出，交给 systemd/journal 或容器日志轮转

## 上线检查清单

- [ ] `WORKSPACE_REGISTRATION` 按使用范围设置
- [ ] `WORKSPACE_TOKEN` 已换成正式值或删除
- [ ] 数据库和 `data/` 有备份
- [ ] `--workers 1`
- [ ] HTTPS 生效（Cookie 的 `Secure` 依赖它）
- [ ] `alembic upgrade head` 已执行
