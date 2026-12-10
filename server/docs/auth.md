# 账号与权限

## 身份模型

用户名就是数据所有者：所有业务表的 `owner` 存 `users.username`。
用户名注册后不可修改，这样历史数据、Halo 导入数据都不需要 id 映射。

## 注册

- 默认开放：`WORKSPACE_REGISTRATION=true`
- 规则：3–32 位，小写字母/数字/`_`/`-`，以字母或数字开头
- 密码：10–128 位，必须同时包含字母和数字
- 第一个注册的用户是 `admin`，其余是 `member`
- 重复用户名返回 409；规则不符返回 400

## 密码存储

Argon2id：`time_cost=2`、`memory_cost=64MB`、`parallelism=2`。
校验失败按用户不存在处理，不区分「用户名错」和「密码错」。

## 会话

- 登录成功生成 32 字节随机串，Cookie 名 `workspace_session`
- 数据库只存 `sha256(raw)`，泄露数据库无法还原会话
- Cookie：`HttpOnly`、`SameSite=Lax`、HTTPS 下 `Secure`、`Path=/`
- 有效期 30 天，滑动续期：最后访问超过 1 天才写一次库
- 登出/改密码会删除会话行；改密码会吊销该用户全部会话

## API 令牌

MCP 和脚本用 `pat_` 开头的个人令牌：

```bash
curl -X POST http://127.0.0.1:8765/apis/api.workspace.halo.run/v1alpha1/auth/tokens \
  -H 'Content-Type: application/json' \
  -b cookies.txt -d '{"name":"mcp"}'
```

返回的 `token` 只显示一次。服务端同样只存 sha256，可随时 `DELETE /auth/tokens/{id}` 吊销。
请求时带 `Authorization: Bearer pat_...`。

## 登录限速

按「用户名 + IP」计数：5 分钟内失败 5 次后返回 429「尝试次数过多，请 5 分钟后再试」。
计数在进程内存里，多实例部署时各自独立；单实例足够。

## 角色与管理后台

- `admin`：可进入 `/admin`，管理用户（创建、停用/启用、改角色、重置密码），查看调用日志，在线调接口
- `member`：只能使用工作台，访问 `/admin` 返回 403
- 第一个注册的用户是 admin；管理员不能停用或降级自己

管理后台入口在设置 → 账号 → 「打开管理后台」。

## 调用日志

- 中间件记录 `/apis/`、`/workspace/api`、`/admin/api` 的请求：时间、用户、方法、路径、状态码、耗时
- 进程内环形缓冲，最多 1000 条，重启清空；不写数据库，避免给每个请求加一次写
- 未登录请求的用户字段显示 `-`

## 用户隔离

- 所有业务查询都带 `owner == 当前用户名`，详情/更新/删除拿不到别人的记录时返回 404
- 备份 `replace=true` 只删当前用户的数据
- 搜索、变更、设置、模板、Agent 全部按 owner 过滤
- 自动报告调度器是唯一遍历所有用户的组件，它只读取配置并写入对应用户的数据

测试证据：`tests/test_platform.py` 里直接写入 `other-user` 的数据，验证列表、详情、更新、删除、搜索、变更、备份都不可见；
`tests/test_auth.py` 用两个真实账号走完整 HTTP 流程验证。

## 兼容通道

旧的单令牌部署可以继续用：`WORKSPACE_TOKEN` 匹配时映射到 `WORKSPACE_OWNER`，
在 `/auth/me` 里返回 `legacy: true`，不能创建个人令牌。新部署建议直接用账号。

## 已知风险

| 风险 | 说明 | 建议 |
|---|---|---|
| 开放注册 | 公网任何人可注册 | 上线前设 `WORKSPACE_REGISTRATION=false`，或加邀请码 |
| 无邮件 | 忘记密码无法自助找回 | 改库或后续加管理员重置 |
| 上传文件 | `/uploads/` 公开，不校验 owner | 多用户公网部署时按用户分目录或加签名 URL |
| 无限速存储 | 图片/技能包只按单文件限制 | 后续可加每用户配额 |
