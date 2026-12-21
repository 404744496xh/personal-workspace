# 账号与权限

## 身份模型

用户名就是数据所有者：所有业务表的 `owner` 存 `workspace_users.username`。用户名注册后不可修改，避免维护「用户名 → id」的映射。

## 注册

- 默认开放：`WORKSPACE_REGISTRATION=true`；管理员可在后台「系统状态」里切换，写入 `data/server-settings.json` 覆盖环境变量默认值。
- 关闭后登录页隐藏注册入口，`GET/POST /register` 与 `POST /api/v1/auth/register` 返回 `403 REGISTRATION_CLOSED`。
- 规则：3–32 位，小写字母 / 数字 / `_` / `-`，以字母或数字开头。
- 密码：10–128 位，必须同时包含字母和数字。
- 第一个注册的用户是 `admin`，其余是 `member`。
- 重复用户名返回 409；规则不符返回 400。

## 密码存储

Argon2id：`time_cost=2`、`memory_cost=64MB`、`parallelism=2`。
校验失败按用户不存在处理，不区分「用户名错」和「密码错」。

## 会话

- 登录成功生成 32 字节随机串，Cookie 名 `workspace_session`。
- 数据库只存 `sha256(raw)`，泄露数据库无法还原会话。
- Cookie：`HttpOnly`、`SameSite=Lax`、HTTPS 下 `Secure`、`Path=/`。
- 有效期 30 天，滑动续期：最后访问超过 1 天才写一次库。
- 登出 / 改密码会删除会话行；改密码会吊销该用户的全部会话；管理员可强制下线指定用户。

## API 令牌

MCP 和脚本用 `pat_` 开头的个人令牌：

```bash
curl -X POST http://127.0.0.1:8000/api/v1/auth/tokens \
  -H 'Content-Type: application/json' \
  -b cookies.txt -d '{"name":"mcp"}'
```

返回的 `token` 只显示一次。服务端同样只存 sha256，可随时 `DELETE /api/v1/auth/tokens/{id}` 吊销。
请求时带 `Authorization: Bearer pat_...`。

## 登录限速

按「用户名 + IP」计数：5 分钟内失败 5 次后返回 429「尝试次数过多，请 5 分钟后再试」。
计数在进程内存里，多实例部署时各自独立；单实例足够。

## 角色与管理后台

- `admin`：可进入 `/admin`，管理用户（创建、停用 / 启用、改角色、重置密码、强制下线、吊销 API 令牌），查看调用日志（含慢请求筛选与导出）、操作审计、系统状态与注册开关，在线调接口。
- `member`：只能使用工作台，访问 `/admin` 返回 403。
- 第一个注册的用户是 admin；管理员不能停用、降级或强制下线自己。
- 管理员操作与登录失败写入 `workspace_admin_audit` 表，在后台「操作审计」查看。

管理后台入口在设置 → 账号 → 「打开管理后台」。

## 调用日志

- 中间件记录 `/api/`、`/workspace/api`、`/admin/api` 的请求：时间、用户、方法、路径、状态码、耗时、IP、User-Agent。
- 进程内环形缓冲，最多 1000 条，重启清空；不写数据库，避免给每个请求加一次写。
- 未登录请求的用户字段显示 `-`。

## 用户隔离

- 所有业务查询都带 `owner == 当前用户名`，详情 / 更新 / 删除拿不到别人的记录时返回 404，不区分「不存在」与「无权访问」。
- 备份 `replace=true` 只删当前用户的数据；导出与快照只包含当前用户。
- 搜索、变更、设置、模板、项目 Agent / Git / Wiki、附件、RAG 索引全部按 owner 过滤。
- 内置技能是全局只读共享资源，不属于任何用户；用户自己导入的 Skill 仍按 owner 隔离。
- 自动报告调度器是唯一遍历所有用户的组件，它只读取各用户配置与数据并写入对应用户名下，不跨用户读取内容。

测试证据：`tests/test_platform.py` 直接写入 `other-user` 的数据，验证列表、详情、更新、删除、搜索、变更、备份都不可见；
`tests/test_auth.py` 用两个真实账号走完整 HTTP 流程验证。

## 兼容通道

旧的单令牌部署可以继续用：`WORKSPACE_TOKEN` 匹配时映射到 `WORKSPACE_OWNER`，在 `/auth/me` 里返回 `legacy: true`，不能创建个人令牌或修改账号资料。新部署建议直接用账号。

## 已知风险与处理建议

| 风险 | 说明 | 建议 |
|---|---|---|
| 开放注册 | 公网任何人可注册 | 上线前在后台「系统状态」关闭自助注册，或设 `WORKSPACE_REGISTRATION=false` |
| 无邮件 | 忘记密码无法自助找回 | 管理员在后台重置密码 |
| 历史上传文件 | 新附件 `/attachments/{id}` 按 owner 校验；未回填元数据的历史 `/uploads/{name}` 只要求登录，不校验 owner | 运行 `scripts/migrate_uploads.py` 回填历史文件，或逐步迁移旧笔记 |
| 附件文本 | PDF / Office 暂未抽文本（`text_status=pending`），图片未做 OCR | RAG 前接对应解析器，再按 `text_status` 建索引 |
| 对象存储凭证 | 预签名 URL 在有效期内可被持有者访问，完成令牌密钥缺失时回落 `WORKSPACE_TOKEN` | 生产单独设置高强度 `UPLOAD_SIGNING_KEY`，缩短 `S3_PRESIGN_EXPIRES`，限制桶权限与 CORS |
| 无限速存储 | 附件 / 技能包只按单文件限制 | 后续可加每用户配额 |
| 登录限速多实例 | 计数在进程内存 | 多实例部署可迁到 Redis 或反向代理限速 |
