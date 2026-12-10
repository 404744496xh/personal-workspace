# 从 Halo 迁移

> 状态：**方案，脚本尚未实现**。当前线上数据仍在 Halo 插件里，独立库只有本地演示数据。

## 原则

1. **线上是唯一权威**：MCP 和子智能体持续写线上，迁移前不要改它们的指向
2. **可重复执行**：按 `name` upsert，支持全量和 `--since` 增量，不能只跑一次
3. **不双写**：切换前只有一个写入方
4. **切换需要停写窗口**：最后几分钟暂停 MCP 写入，跑完增量再切

## 数据源

Halo 的 PostgreSQL `extensions` 表：

```sql
select api_version, kind, name, spec
from extensions
where api_version like 'workspace.halo.run/%';
```

每个 kind 对应一张新表：

| Halo kind | 新表 | 说明 |
|---|---|---|
| `WorkspaceProject` | `workspace_projects` | modules/links/tags/statusHistory 原样进 JSON |
| `WorkspaceTodo` | `workspace_todos` | spec 字段基本同名，owner 取 spec.owner |
| `WorkspaceNote` | `workspace_notes` | content 为 Markdown |
| `WorkspaceQuickCmd` | `workspace_commands` | |
| `WorkspaceSkill` | `workspace_skills` | files 是 JSON 数组，可直接迁移 |
| `WorkspaceProjectAgents` | `workspace_project_agents` | (owner, project) 唯一 |
| `WorkspaceSyncLog` | `workspace_sync_log` | 可按需丢弃，重建不影响使用 |

时间字段：Halo 的 `spec.createdAt` 是 ISO 字符串，转换后写入 `created_at`；缺失时用 `metadata.creationTimestamp`。

## 用户映射

- 工作台的 owner 是 Halo 用户名
- 迁移时为每个出现的 owner 建一条 `workspace_users`（`username` 相同、`role=member`）
- 密码不迁移：生成一次性随机密码，用户首次登录后用 `/auth/password` 修改
- 也可以只迁一个账号：把其他 owner 的数据归属映射到你自己的用户名

## 导入脚本设计

计划放 `server/scripts/import_from_halo.py`，参数：

```
--source postgresql://...      Halo 库（只读）
--target postgresql+asyncpg://...  独立库
--dry-run                      只统计、不写
--since 2026-12-01T00:00:00Z   只导入该时间之后有变化的记录
--user-map halo_name=local_name  用户名映射，可重复
--attachments                  导出附件到 WORKSPACE_DATA_DIR/uploads
```

执行逻辑：

1. 读 `extensions`，按 kind 分组，统计条数
2. `--dry-run` 打印每类条数和抽样，退出
3. 按 name upsert 到对应表；状态、标签等字段做与插件相同的归一化
4. 附件：扫描文档正文里的 `/apis/api.console.halo.run/.../attachments/...` 或 `upload/...` URL，
   下载后写入 `uploads/`，并替换正文 URL
5. 最后写一条汇总日志（导入条数、跳过条数、失败明细）

## 切换步骤

1. **预演**：`--dry-run` 对比条数，抽样核对 10 条待办/文档/项目
2. **首次全量**：导入到独立库，前端临时指向新服务，逐页走查
3. **修复差异**：按 diff 调整字段映射，脚本保持幂等
4. **停写切换**（建议低峰期，5–10 分钟）：
   - 暂停 MCP 写入（停子智能体或改配置）
   - 跑最后一次 `--since`
   - 前端和 MCP 的 base URL 指向新服务
   - 用账号登录验证，恢复写入
5. **观察期**：插件保持只读但不卸载，至少一周
6. **下线插件**：确认无回退需求后再卸载

## 回滚

- 切换前 `pg_dump` 独立库
- 切回插件只需把 base URL 改回去；切换窗口内新写入的数据会丢失，这是停写窗口要尽量短的原因

## 校验清单

- [ ] 七类实体条数与线上一致
- [ ] 待办的项目/标签引用都能对应到新项目
- [ ] 文档关联的待办 name 已重映射
- [ ] 技能包的 files 数量和大小一致
- [ ] 图片 URL 可访问
- [ ] 报告能正常生成（AI 配置已填）
- [ ] 搜索、变更、备份各走一遍
