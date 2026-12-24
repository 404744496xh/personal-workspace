<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  query?: string
}>()

interface GuideSection {
  id: string
  title: string
  keywords: string
}

const SECTIONS: GuideSection[] = [
  {
    id: 'start',
    title: '快速开始与设置',
    keywords: '快速开始 概览 导航 侧栏 设置 保存 主题 深色 全局搜索 快捷键 项目卡片 按钮 界面'
  },
  {
    id: 'todos',
    title: '待办',
    keywords: '待办 优先级 截止日期 循环任务 重复 完成 不用处理 置顶 来源 Agent 分组 视图 CSV 导出 粘贴导入'
  },
  {
    id: 'projects',
    title: '项目与环境',
    keywords: '项目 状态 阶段时间线 标签 模块 环境 URL 变量 鉴权 默认鉴权 自动登录 Token 仓库 Git AGENTS Wiki Skill 项目卡片'
  },
  {
    id: 'api',
    title: 'API 调试',
    keywords: 'API 调试 请求 响应 环境变量 baseUrl 鉴权 认证 Bearer Basic API Key 自动获取 Token 刷新 登录 Swagger OpenAPI cURL FormData 文件 分组 排序 最近使用 更新时间 方法筛选 历史 查找 下载 放大 分隔条 窄屏 快捷键 AI 助手 对话 请求体 响应 排查 文档 字段树 Markdown 示例 Enum'
  },
  {
    id: 'notes',
    title: '文档与图',
    keywords: '文档 笔记 Markdown Vditor 模板 AI 摘要 AI 修改 Excalidraw 内嵌 代码块 预览 编辑 附件 查找替换 图'
  },
  {
    id: 'commands',
    title: '快捷命令',
    keywords: '快捷命令 命令 片段 分类 标签 复制'
  },
  {
    id: 'tools',
    title: '工具箱',
    keywords: '工具箱 JSON 对比 Base64 URL JWT 哈希 HMAC UUID 随机密码 Diff 正则 文本整理 命名转换 时间戳 颜色 本地'
  },
  {
    id: 'skills',
    title: 'Skill、AGENTS 与项目 Wiki',
    keywords: 'Skill SKILL.md ZIP 导入 导出 repo-wiki archify AGENTS.md 项目 Wiki 架构 流程 状态 生成 增量'
  },
  {
    id: 'reports',
    title: 'AI 报告',
    keywords: 'AI 报告 周报 月报 年终总结 模板 自动生成 定时 最后工作日 负责人 通用写作要求 项目汇总'
  },
  {
    id: 'vault',
    title: '保险箱',
    keywords: '保险箱 密码 密钥 AES-256-GCM 分类 预设 剪贴板 备份 恢复 本地加密'
  },
  {
    id: 'backup',
    title: '备份与恢复',
    keywords: '备份 恢复 ZIP 快照 自动备份 合并 覆盖 导入 导出 保留份数'
  },
  {
    id: 'account',
    title: '账号、令牌与 MCP',
    keywords: '账号 密码 头像 令牌 token 个人访问令牌 pat MCP 客户端 Bearer 工具 权限 吊销 管理后台'
  }
]

function hint(key: string): string {
  return `{{${key}}}`
}

const LOGIN_BODY = `{
  "username": "${hint('username')}",
  "password": "${hint('password')}"
}`
const REFRESH_BODY = `{
  "refresh": "${hint('refreshToken')}"
}`
const EXCALIDRAW_REF = `\`\`\`excalidraw
用户登录流程
\`\`\``
const EXCALIDRAW_JSON = `\`\`\`excalidraw
{"type":"excalidraw","elements":[],"appState":{},"files":{}}
\`\`\``

const term = computed(() => (props.query ?? '').trim().toLowerCase())
const sections = computed(() => {
  if (!term.value) return SECTIONS
  const matched = SECTIONS.filter((item) =>
    `${item.title} ${item.keywords}`.toLowerCase().includes(term.value))
  return matched.length ? matched : SECTIONS
})

function visible(id: string): boolean {
  return sections.value.some((item) => item.id === id)
}

function jump(id: string): void {
  document.getElementById(`ws-guide-${id}`)?.scrollIntoView({
    behavior: 'smooth',
    block: 'start'
  })
}
</script>

<template>
  <div class="ws-guide">
    <header class="ws-guide-head">
      <div>
        <h3 class="ws-guide-title">使用手册</h3>
        <p class="ws-guide-sub">
          按模块整理工作台的常用操作。顶部搜索框可搜索设置项和说明内容；点击下方目录可直接跳到对应章节。
        </p>
      </div>
      <span class="ws-guide-count">{{ sections.length }} / {{ SECTIONS.length }} 节</span>
    </header>

    <nav class="ws-guide-toc" aria-label="使用手册目录">
      <button
        v-for="item in sections"
        :key="item.id"
        type="button"
        @click="jump(item.id)"
      >{{ item.title }}</button>
    </nav>

    <section
      v-if="visible('start')"
      id="ws-guide-start"
      class="ws-guide-section"
    >
      <h4>快速开始与设置</h4>
      <p class="ws-guide-p">
        左侧导航按业务模块组织：概览、待办、项目、笔记、命令、API、文档、报告，工具箱固定在底部图标区；Skill 管理在「设置 → Skill」中。底部可打开全局搜索、账号设置与深浅主题切换。
        数据按账号隔离，换浏览器或清理浏览器缓存前建议先做备份。
      </p>

      <div class="ws-guide-label">全局搜索</div>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p>搜索范围包含项目、待办、文档、图、API 请求和快捷命令；点击命中项会跳到对应模块并带入筛选，不会修改数据。</p>
        </div>
      </div>

      <div class="ws-guide-label">设置页的使用方式</div>
      <div class="ws-guide-kv-list">
        <div class="ws-guide-kv">
          <span class="ws-guide-k">右上角保存</span>
          <span>保存快捷键、AI 设置、报告设置和自动备份等表单配置；快捷键保存后需要刷新页面才生效。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">立即生效</span>
          <span>导航排序/隐藏、项目卡片按钮、保险箱、账号资料与令牌修改会立即生效，不需要点保存。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">导航</span>
          <span>可以直接在左侧栏拖动模块排序；也可以在「设置 → 导航」上下移动或隐藏，至少保留一个模块显示。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">项目卡片</span>
          <span>设置卡片右上角快捷按钮的顺序与显隐；每张卡片最多直接显示 6 个按钮，右键菜单仍列出全部操作。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">快捷键</span>
          <span>
            默认 <code class="ws-guide-code">z + d + v</code> 折叠/展开侧栏与工具区，<code class="ws-guide-code">n + t</code> 快速新建待办，
            <code class="ws-guide-code">s + s</code> 聚焦全局搜索，<code class="ws-guide-code">[</code> / <code class="ws-guide-code">]</code> 切换上一个/下一个侧栏模块；
            以上均可在「设置 → 快捷键」中自定义。按顺序连续按下、间隔不超过 1.5 秒；焦点在输入框或编辑器时不触发。
          </span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">AI 设置</span>
          <span>可配置多个 OpenAI 兼容模型并选当前使用模型，还能为报告生成、待办导入、笔记修改/摘要、项目 Wiki、API 助手分别指定模型（未指定跟随当前模型）；先点「测试连接」确认可用，文档 AI 摘要/修改、报告和项目 Wiki 生成依赖这里。</span>
        </div>
      </div>
    </section>

    <section
      v-if="visible('todos')"
      id="ws-guide-todos"
      class="ws-guide-section"
    >
      <h4>待办</h4>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">新建：</span>点击新建，或使用快捷键 <code class="ws-guide-code">n + t</code>。可填标题、详情、优先级（高/中/低）、项目、标签（模块）、记录人、截止日期和循环规则。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">循环任务：</span>按每天/每周/每月/每年自动生成下一条；系统生成条目标有「Loop/自动生成」标记，手动创建与 Agent 记录来源可在筛选中区分。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">完成与不用处理：</span>勾选即完成，可标记「不用处理」而非删除；需要找回时把状态筛选切到「已完成」或「不用处理」，可恢复或重新打开。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">筛选和视图：</span>支持关键词、状态、优先级、来源、项目、标签、截止日期及完成/不用处理时间筛选，支持排序、列表/分组视图；常用筛选可以「保存当前筛选」为视图，也可以导出当前视图 CSV 或粘贴导入待办。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">概览联动：</span>概览页日历、待办统计、到期汇总和项目卡片都可点击跳转到待办并应用对应筛选；待办标题旁可查看关联文档/图。</p>
        </div>
      </div>
    </section>

    <section
      v-if="visible('projects')"
      id="ws-guide-projects"
      class="ws-guide-section"
    >
      <h4>项目与环境</h4>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">项目卡片：</span>点击卡片编辑项目；右上角快捷按钮可配置；右键菜单提供查看待办、文档、关联命令、API、图、项目 Wiki、Git 历史、AGENTS.md、Skill 等入口。右侧的「API 调试」按钮只在项目已有 API 请求时出现，右键菜单始终保留入口。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">状态与时间线：</span>项目状态为未开始、开发中、测试中、已上线、维护中、已归档；可编辑每段阶段开始日期，误操作可删除阶段回退。归档项目默认折叠，可点击「显示已归档」查看；「不参与汇报」的项目不进入周报/月报/年终总结。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">标签与模块：</span>模块也是待办、文档、图上的分类标签，最多 20 个；重命名模块会同步更新该项目下待办/文档/图中的标签。标签用于项目卡片的轻量标记，最多 10 个。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">仓库与本地同步：</span>可关联多个代码仓库和默认分支，本机版可填本地文件夹；项目卡片上的「Git 历史」支持从本地仓库同步提交；「AGENTS.md」按项目编辑项目约定；「关联 Skill」管理项目使用的 Skill 包。</p>
        </div>
      </div>

      <div class="ws-guide-label">环境 URL、变量与默认鉴权（重点）</div>
      <p class="ws-guide-p">
        在「项目 → 编辑 → 环境 URL」中维护开发/测试/生产等环境。每个环境包含 URL、变量和默认鉴权，API 调试与 Swagger 导入都按所选环境解析。
      </p>
      <div class="ws-guide-kv-list">
        <div class="ws-guide-kv">
          <span class="ws-guide-k">环境 URL</span>
          <span>例如开发环境 <code class="ws-guide-code">http://127.0.0.1:8000</code>，测试/生产填对应域名。API 请求写相对路径 <code class="ws-guide-code">/api/users/</code> 或 <code class="ws-guide-code">{{ hint('baseUrl') }}/api/users/</code> 时会拼上当前环境 URL。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">环境变量</span>
          <span>点环境卡片上的「变量」添加键值，最多 50 个；API 请求 URL、参数、请求头、Body、FormData 和认证字段里都可用 <code class="ws-guide-code">{{ hint('变量名') }}</code> 引用。<code class="ws-guide-code">baseUrl</code> 自动等于环境 URL，也可被同名变量覆盖。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">默认鉴权</span>
          <span>点环境卡片上的「鉴权」选择 无/Bearer Token/Basic Auth/API Key。Bearer 可启用「自动获取 / 刷新 Token」，凭证字段同样支持变量引用。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">使用建议</span>
          <span>每个环境使用独立账号：在变量中加入 <code class="ws-guide-code">username</code>、<code class="ws-guide-code">password</code>（或 token）；不要把正式环境线上密码写进代码或共享文档。</span>
        </div>
      </div>
    </section>

    <section
      v-if="visible('api')"
      id="ws-guide-api"
      class="ws-guide-section"
    >
      <h4>API 调试</h4>
      <p class="ws-guide-p">
        入口：左侧「API」，或项目卡片的「API 调试 / 右键 → 查看 API 请求」。在项目内进入时会自动带入项目筛选和项目上下文。
      </p>

      <div class="ws-guide-label">1. 基本流程</div>
      <div class="ws-guide-steps">
        <div class="ws-guide-step">
          <span class="ws-guide-num">1</span>
          <p><span class="ws-guide-strong">选项目和环境</span>：请求可以关联项目并选择环境；关联项目后才能设置分组、环境和跟随环境鉴权。</p>
        </div>
        <div class="ws-guide-step">
          <span class="ws-guide-num">2</span>
          <p><span class="ws-guide-strong">填方法与 URL</span>：URL 可写完整地址，也可以写相对路径或带变量；URL 下方会显示「实际请求」和当前环境变量。</p>
        </div>
        <div class="ws-guide-step">
          <span class="ws-guide-num">3</span>
          <p><span class="ws-guide-strong">配置参数/请求头/请求体/认证</span>：参数和请求头只有勾选且名非空才发送；请求体会按类型处理。</p>
        </div>
        <div class="ws-guide-step">
          <span class="ws-guide-num">4</span>
          <p><span class="ws-guide-strong">保存并发送</span>：保存只保存请求配置；发送走工作台后端代理（绕过浏览器 CORS，不携带工作台登录 Cookie）。仅支持 http/https，超时 30 秒，响应体最多返回 2MB，超出会标记「已截断」。</p>
        </div>
      </div>

      <div class="ws-guide-label">2. 请求认证（Auth）</div>
      <div class="ws-guide-kv-list">
        <div class="ws-guide-kv">
          <span class="ws-guide-k">跟随环境（默认）</span>
          <span>使用请求所选项目环境的默认鉴权；切换环境时认证方式和凭证自动切换。新请求、cURL 导入和 Swagger 导入默认都是这个模式，环境未配置鉴权时不附加认证。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">无</span>
          <span>不自动附加认证信息；需要时也可以手动写在请求头/查询参数里。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">Bearer Token</span>
          <span>发送时写 <code class="ws-guide-code">Authorization: Bearer &lt;token&gt;</code>，覆盖同名请求头；Token 支持写固定值或 <code class="ws-guide-code">{{ hint('token') }}</code> 引用环境变量。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">Basic Auth</span>
          <span>填写用户名、密码，发送时按 Base64(用户名:密码) 生成 <code class="ws-guide-code">Authorization: Basic ...</code>。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">API Key</span>
          <span>填写 Key 名称和值，并选择加入 Header 或 Query 参数；名称和值都支持变量引用。</span>
        </div>
      </div>
      <div class="ws-guide-tip ws-guide-note">
        请求认证页的「认证」标签上会显示当前认证来源（如「环境·Bearer」）。如果某个接口不需要鉴权，把该请求的认证改成「无」即可，不会影响其他请求。
      </div>

      <div class="ws-guide-label">3. 环境默认鉴权与自动获取 Token（重点）</div>
      <p class="ws-guide-p">
        当接口需要登录态且 Token 会过期时，不需要每次手动粘贴。配置一次环境自动登录后，所有「跟随环境」的请求会自动复用、刷新或重新登录。
      </p>
      <div class="ws-guide-steps">
        <div class="ws-guide-step">
          <span class="ws-guide-num">1</span>
          <p>进入「项目 → 编辑 → 环境 URL」，点对应环境的 <span class="ws-guide-strong">鉴权</span>，选择 <span class="ws-guide-strong">Bearer Token</span>。</p>
        </div>
        <div class="ws-guide-step">
          <span class="ws-guide-num">2</span>
          <p>勾选 <span class="ws-guide-strong">自动获取 / 刷新 Token（Token 过期自动登录）</span>，填写登录信息：</p>
        </div>
      </div>
      <div class="ws-guide-kv-list">
        <div class="ws-guide-kv">
          <span class="ws-guide-k">登录地址</span>
          <span>相对路径按环境 URL 拼接（如 <code class="ws-guide-code">/api/users/login/</code>），也可写完整 http/https 地址。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">Token 字段路径</span>
          <span>登录响应 JSON 中取 Token 的字段路径，默认 <code class="ws-guide-code">access</code>；嵌套字段用点号，如 <code class="ws-guide-code">data.access</code>。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">登录请求体（JSON）</span>
          <span>支持环境变量，例如：<pre class="ws-guide-pre">{{ LOGIN_BODY }}</pre></span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">刷新地址（可选）</span>
          <span>例如 <code class="ws-guide-code">/api/token/refresh/</code>；不填时 Token 过期会直接重新登录。</span>
        </div>
        <div class="ws-guide-kv">
          <span class="ws-guide-k">Refresh 字段路径 / 刷新请求体</span>
          <span>默认 <code class="ws-guide-code">refresh</code>；刷新请求体里可用 <code class="ws-guide-code">{{ hint('refreshToken') }}</code> 引用上次保存的刷新令牌：<pre class="ws-guide-pre">{{ REFRESH_BODY }}</pre></span>
        </div>
      </div>
      <div class="ws-guide-steps">
        <div class="ws-guide-step">
          <span class="ws-guide-num">3</span>
          <p>点环境卡片「变量」，添加 <code class="ws-guide-code">username</code>、<code class="ws-guide-code">password</code> 并按环境填入各自账号；登录/刷新请求体里引用的其他变量也在这里定义。</p>
        </div>
        <div class="ws-guide-step">
          <span class="ws-guide-num">4</span>
          <p>请求的「认证」保持「跟随环境」即可。切换环境就会使用对应环境的账号和自动登录配置。</p>
        </div>
      </div>
      <div class="ws-guide-tip ws-guide-note">
        工作机制：发送前检查 Token 缓存（浏览器按项目+环境存 localStorage，MCP 进程内缓存）；JWT 带过期时间时会在快过期前自动刷新。刷新失败或过期会重新登录；业务请求返回 401 时自动刷新/登录并重试一次。环境变量或鉴权配置变化后缓存自动失效。登录/刷新请求使用后端代理发送，不写入发送历史。请求认证页可点「清除缓存 Token」强制下次重新登录。
      </div>
      <div class="ws-guide-tip ws-guide-note">
        以纳诺培训系统为例：登录地址 <code class="ws-guide-code">/api/users/login/</code>、Token 字段 <code class="ws-guide-code">access</code>、Refresh 字段 <code class="ws-guide-code">refresh</code>、刷新地址 <code class="ws-guide-code">/api/token/refresh/</code>；各环境的账号密码放在环境变量里。请只在获得授权时访问测试/正式环境，默认先用本地开发环境验证。
      </div>

      <div class="ws-guide-label">4. 分组、Body 与 FormData</div>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">分组：</span>关联项目后可填写分组（最多 32 字）；侧栏默认按分组折叠展示，可点筛选栏右侧按钮在分类视图和列表视图间切换（选择会记住），也可用排序按钮切换「最近使用」（默认）或「更新时间（新→旧 / 旧→新）」（排序方式也会记住）；项目筛选与搜索框内右侧的方法筛选也会记住，方法可选 GET / POST / PUT / PATCH / DELETE / HEAD / OPTIONS；搜索也会匹配分组名。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">Body 类型：</span>无 / JSON / 文本 / FormData。JSON 可点「格式化 JSON」整理；文本和 JSON 内容支持 <code class="ws-guide-code">{{ hint('变量') }}</code> 替换；没有显式 Content-Type 时会自动补 <code class="ws-guide-code">application/json</code> 或文本类型。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">FormData：</span>每行选择文本或文件字段，勾选后才发送。文本值支持变量；文件字段点「选择文件」选中真实文件后随请求以 multipart/form-data 上传。切换标签页不会丢文件，但发送历史不保存文件内容，恢复历史后需要重新选择。</p>
        </div>
      </div>

      <div class="ws-guide-label">5. 响应查看与布局</div>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">响应信息：</span>顶部显示状态码/状态文本、耗时、大小和 Content-Type；可切换 Body / Headers、原始/美化，支持复制。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">查找：</span>点「查找」或按 <code class="ws-guide-code">Ctrl/⌘ + F</code>，输入关键词后高亮匹配；<code class="ws-guide-code">Enter</code> 下一个、<code class="ws-guide-code">Shift + Enter</code> 上一个、<code class="ws-guide-code">Esc</code> 关闭。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">下载：</span>「下载」保存文本响应或二进制响应；二进制（图片、PDF、压缩包等）不显示文本预览，只显示大小/类型和下载按钮。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">放大空间：</span>请求区右上角的放大按钮可让编辑区占满右侧区域；响应区的「放大」可让响应区占满；再点「还原」回到双栏。请求/响应之间有可拖动分隔条，拖动分配高度，双击分隔条恢复自动比例。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">窄屏 / 分屏窗口：</span>宽度不足时左侧请求列表收进顶部「请求列表」抽屉，右侧改为「编辑请求 / 查看响应」两个标签独立占满；发送请求或出现本地错误会自动切到响应。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">快捷键：</span><code class="ws-guide-code">Ctrl/⌘ + Enter</code> 发送，<code class="ws-guide-code">Ctrl/⌘ + S</code> 保存，<code class="ws-guide-code">Ctrl/⌘ + F</code> 在响应中查找。</p>
        </div>
      </div>

      <div class="ws-guide-label">6. 发送历史</div>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p>每次真实发送成功或失败都会记录，侧栏切换「历史」查看；每个用户只保留最近 100 条，自动登录/刷新请求不记录。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p>点击历史可恢复到编辑器（标题、项目、环境、 URL、参数、请求头、Body、认证等），恢复后作为新请求编辑/保存，不会自动覆盖原保存请求；文件字段需重新选择。右键可删除单条，列表上方可清空全部。</p>
        </div>
      </div>

      <div class="ws-guide-label">7. cURL 与 Swagger / OpenAPI 导入</div>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">cURL：</span>点侧栏「新建」菜单里的「导入 cURL」，粘贴以 curl 开头的命令，解析方法、URL、查询参数、请求头、JSON/文本/表单请求体以及 Bearer/Basic 认证并填入编辑器；文件字段只解析文件名，发送前需重新选文件。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">Swagger / OpenAPI：</span>点侧栏「新建」菜单里的「导入 Swagger」，选项目和环境，可从地址或本地 JSON 文件导入（OpenAPI 3.x / Swagger 2.0 JSON，最大 5MB）。每个项目的 Swagger 同步地址会保存在项目设置里（也可在导入成功后自动记住），下次打开弹窗自动带入，选项目后直接点「导入 / 同步」即可。接口路径保存为相对路径（保留原始尾斜杠），按当前环境 URL 拼接；<code class="ws-guide-code">tags[0]</code> 写入分组，multipart/form-data 或 Swagger 2 formData 转 FormData 字段，binary 标为文件字段。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">同步与去重：</span>按「方法 + 路径」匹配已有 SWAGGER 请求；勾选「同步已有接口」会更新规格字段（标题、参数、请求体、请求头、分组、FormData 字段），保留已选环境和认证设置，并移除文档中已不存在的 SWAGGER 导入接口（手动创建的请求不受影响）；只有内容真正变化的接口才会写入并排在列表前面，未变化接口计入跳过；本次更新 / 新增的接口会显示「已更新」/「新增」标记，所在分组自动展开；标记存在浏览器会话里，刷新或切换模块仍在，关闭标签页 / 新会话后消失，同一项目再次同步会替换为新一批标记；不勾选则跳过已有接口且不删除。新导入请求默认认证为「跟随环境」。导入完整文档会导入其中全部接口，只想保留核心接口时可先准备筛选后的 Swagger JSON。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">文档标签页：</span>请求区的「文档」标签按字段树展示参数、请求体和响应文档：字段名旁红色 <code class="ws-guide-code">*</code> 标必填，显示字段类型、Enum 可选值、默认值与示例，说明文字按 Markdown 渲染（行内代码、代码块、加粗、列表）；对象与数组可展开 / 收起，请求体有示例时可在「字段说明」和「示例值」间切换，响应字段说明弹窗也按同样方式展示。</p>
        </div>
      </div>
      <div class="ws-guide-label">8. AI 助手</div>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">入口：</span>请求区右上角「AI」按钮、Body 区的「AI 写请求体」或响应区的「AI 解释」均可打开 AI 助手面板，需要先在「设置 → AI 设置」配置可用模型。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">能做什么：</span>对话式写/改请求体，补全或修改参数、请求头、方法、URL，根据接口描述或文档生成请求，解释响应状态码与字段，排查失败原因，根据响应生成 TypeScript 类型等；快捷提问按钮只预填提示词，可再补充要求后发送。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">应用与脱敏：</span>AI 给出的修改以「建议修改」卡片展示，点「应用到请求」写入当前编辑区，不会自动保存，确认后需点保存。请求上下文会自动携带当前请求和最近响应，认证配置不会发送，敏感请求头/参数和响应头的值在发送给模型前脱敏为 <code class="ws-guide-code">***</code>；切换请求会清空当前对话。</p>
        </div>
      </div>
    </section>

    <section
      v-if="visible('notes')"
      id="ws-guide-notes"
      class="ws-guide-section"
    >
      <h4>文档与图</h4>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">统一列表：</span>文档和 Excalidraw 图放在同一列表，可按关键词、项目、标签、关联待办和类型筛选；点「新建」可选择新建文档或新建图。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">文档编辑：</span>使用 Markdown（Vditor）；可关联项目、标签和待办，支持文档模板、图片/附件上传、AI 摘要、AI 修改（按你的意见改写正文）、查找替换；右键可复制标题/摘要或导出 Markdown。AI 功能需要先在「设置 → AI 设置」配置可用模型。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">文档内嵌图：</span>在正文中插入 <code class="ws-guide-code">excalidraw</code> 代码块，内容写已保存图的 <code class="ws-guide-code">name</code>（UUID）或精确标题，点击图块可打开编辑器，块上「源码」可回到代码；也可以直接粘贴以 <code class="ws-guide-code">{</code> 开头的 <code class="ws-guide-code">.excalidraw</code> JSON（仅内嵌渲染，不关联图）。编辑/保存原图后文档内预览会刷新。</p>
        </div>
      </div>
      <div class="ws-guide-2col">
        <div class="ws-guide-card">
          <div class="ws-guide-card-title">引用已保存的图</div>
          <pre class="ws-guide-pre">{{ EXCALIDRAW_REF }}</pre>
        </div>
        <div class="ws-guide-card">
          <div class="ws-guide-card-title">直接内嵌场景 JSON</div>
          <pre class="ws-guide-pre">{{ EXCALIDRAW_JSON }}</pre>
        </div>
      </div>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">图：</span>图是 Excalidraw 场景，可编辑形状、文字、连线等；保存后导出为 SVG 预览用于文档内嵌。图本身也支持关联项目、标签、待办，便于按项目筛选。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">附件：</span>文档图片附件由服务端对象存储保存，按账号鉴权；上传失败会保留本地错误提示，不影响正文保存。</p>
        </div>
      </div>
    </section>

    <section
      v-if="visible('commands')"
      id="ws-guide-commands"
      class="ws-guide-section"
    >
      <h4>快捷命令</h4>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p>保存常用命令片段，可设置标题、命令内容、备注、分类、标签和关联项目；在命令页可按关键词、分类、项目筛选，点击即可复制命令。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p>项目卡片如果有该项目的命令，会显示「查看关联命令」入口；右键项目也可以进入。</p>
        </div>
      </div>
    </section>

    <section
      v-if="visible('tools')"
      id="ws-guide-tools"
      class="ws-guide-section"
    >
      <h4>工具箱</h4>
      <p class="ws-guide-p">
        工具箱里的工具全部在浏览器本地运行，输入内容不会上传服务器，也不写入账号数据：包括 JSON 工作台/对比、Base64 与 URL 编解码、JWT 解码、哈希/HMAC、UUID、随机密码、文本 Diff、正则、文本整理、命名转换、时间戳、URL 解析、颜色转换等。
        从左侧导航「工具箱」进入，顶部可搜索切换工具；最近使用的工具只保存在当前浏览器。
      </p>
    </section>

    <section
      v-if="visible('skills')"
      id="ws-guide-skills"
      class="ws-guide-section"
    >
      <h4>Skill、AGENTS 与项目 Wiki</h4>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">Skill：</span>Skill 是带 <code class="ws-guide-code">SKILL.md</code> 的目录或 ZIP 包，可在「设置 → Skill」中导入（ZIP 最大 10MB）、导出、关联项目；导入同名 slug 默认跳过，勾选覆盖才替换。内置 <code class="ws-guide-code">repo-wiki</code> 和 <code class="ws-guide-code">archify</code> 只读共享，不占用户数据。MCP 的 <code class="ws-guide-code">get_skill</code> 可读取 Skill 内容。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">AGENTS.md：</span>每个项目可维护自己的 AGENTS.md，项目卡片按钮或右键进入编辑；本机版关联本地仓库路径后，可从本地同步 AGENTS 和 Skill 信息。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">项目 Wiki：</span>先在设置中配好 AI 模型。项目有仓库/本地路径时，可在项目卡片的 Wiki 入口触发生成；后台任务会分析仓库，生成系统总览、业务域架构图、流程图、状态图等页面，支持增量更新和进度查看。</p>
        </div>
      </div>
    </section>

    <section
      v-if="visible('reports')"
      id="ws-guide-reports"
      class="ws-guide-section"
    >
      <h4>AI 报告</h4>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">生成：</span>在概览页日历右上角生成 AI 周报 / 月报 / 年终总结；报告按项目汇总「做成了什么、推进到什么程度」，不是把待办直接罗列。生成后会保存为文档，可在报告页打开、编辑、删除。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">模板与口径：</span>在「设置 → 报告」里配置报告人姓名、团队名称、通用写作要求和周报/月报/年终模板；不参与汇报的项目会自动排除；报告生成的周期统计按带时区的时间过滤。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">自动生成：</span>设置页可开启周报/月报/年终总结定时生成（按服务器时区；周报选星期，月报可选某天、最后一天或最后一个工作日，年终选月日和时间）；到点后当天可补跑，生成同标题文档，需先保存一次设置定时才会记录执行账号。可关联到具体待办，留空则自动匹配同名待办；生成完成后会把关联待办标记为完成。</p>
        </div>
      </div>
    </section>

    <section
      v-if="visible('vault')"
      id="ws-guide-vault"
      class="ws-guide-section"
    >
      <h4>保险箱</h4>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p>在「设置 → 保险箱」启用。密码和密钥在浏览器本地用 AES-256-GCM 加密，服务端只存密文；密钥自动保存在当前浏览器，打开无需输入主密码。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p>支持分类和多种预设（登录密码、API Key、SSH、数据库、服务器、支付、恢复码等），可搜索、显示、复制；复制 30 秒后自动清剪贴板；支持导出/恢复加密备份。备份文件内含解密密钥，请妥善保管；换浏览器或清缓存前务必先导出备份。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p>保险箱不进入全局搜索、RAG、AI 报告、普通备份与 MCP；旧版主密码只用于一次性迁移。</p>
        </div>
      </div>
    </section>

    <section
      v-if="visible('backup')"
      id="ws-guide-backup"
      class="ws-guide-section"
    >
      <h4>备份与恢复</h4>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">备份内容：</span>ZIP 包含待办、项目（环境 URL、变量、默认鉴权与自动登录配置）、快捷命令、文档、图、Skill 包、项目 AGENTS.md、项目 Wiki、Git 历史、文档模板与设置、文档引用的图片附件；单包最大 512MB。内置 Skill、保险箱和客户端 Token 缓存不包含在普通备份里；API 发送历史不导出。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">手动与快照：</span>「导出 ZIP」下载完整备份，「导入 ZIP」支持合并导入或覆盖导入；「新建备份」会在服务器保存一份快照，可恢复、下载或删除。恢复前默认会先生成一份「恢复前」备份。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">覆盖 vs 合并：</span>覆盖恢复会先删除当前账号的业务数据再导入（发送历史也会清空）；合并保留现有数据再导入，可能产生重复项。自动备份可设置每天时间与保留份数，只自动清理超出份数的旧自动备份，手动/恢复前备份不自动删除。</p>
        </div>
      </div>
    </section>

    <section
      v-if="visible('account')"
      id="ws-guide-account"
      class="ws-guide-section"
    >
      <h4>账号、令牌与 MCP</h4>
      <div class="ws-guide-list">
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">账号：</span>「设置 → 账号」可改显示名称、头像、密码；密码至少 10 位且含字母和数字，修改后其他设备会话失效。管理员账号可从账号区打开管理后台。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">个人访问令牌：</span>在账号区生成 <code class="ws-guide-code">pat_...</code> 令牌，只显示一次；用于 MCP 或脚本调用 API，请求头带 <code class="ws-guide-code">Authorization: Bearer &lt;令牌&gt;</code>。不需要时立即吊销。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">MCP 接入：</span>本地构建 <code class="ws-guide-code">mcp/dist/index.js</code> 后，在支持 stdio 的 AI 客户端配置命令 <code class="ws-guide-code">node &lt;仓库路径&gt;/mcp/dist/index.js</code>，环境变量 <code class="ws-guide-code">WORKSPACE_BASE_URL</code> 指向工作台地址、<code class="ws-guide-code">WORKSPACE_TOKEN_FILE</code> 指向保存令牌的文件（或 <code class="ws-guide-code">WORKSPACE_TOKEN</code>）。当前版本未内置远程 MCP 入口。</p>
        </div>
        <div class="ws-guide-row">
          <span class="ws-guide-dot"></span>
          <p><span class="ws-guide-strong">MCP 能力：</span>可读写待办、项目、文档、图、快捷命令、Skill、项目 Wiki、API 请求与发送历史，并支持全局搜索；API 请求的发送会自动解析环境变量、跟随环境鉴权/自动登录并处理 401 重试。没有删除类工具，删除需回工作台页面操作；令牌权限等同账号本身，注意保管。</p>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.ws-guide {
  --g-text: #18181b;
  --g-muted: #52525b;
  --g-faint: #a1a1aa;
  --g-line: rgba(0, 0, 0, 0.08);
  --g-soft: rgba(0, 0, 0, 0.035);
  --g-code: rgba(0, 0, 0, 0.055);
  --g-warn-bg: rgba(217, 119, 6, 0.09);
  --g-warn: #92400e;
  --g-accent-bg: rgba(37, 99, 235, 0.08);
  --g-accent: #1d4ed8;
  display: flex;
  flex-direction: column;
  gap: 12px;
  color: var(--g-text);
  font-size: 12px;
  line-height: 1.65;
}

:global(#workspace-app[data-ws-theme="dark"]) .ws-guide {
  --g-text: #ededed;
  --g-muted: #a1a1a1;
  --g-faint: #a1a1a1;
  --g-line: rgba(255, 255, 255, 0.1);
  --g-soft: rgba(255, 255, 255, 0.05);
  --g-code: rgba(255, 255, 255, 0.08);
  --g-warn-bg: rgba(251, 191, 36, 0.1);
  --g-warn: #fcd34d;
  --g-accent-bg: rgba(96, 165, 250, 0.14);
  --g-accent: #93c5fd;
}

.ws-guide-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.ws-guide-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
}

.ws-guide-sub {
  margin: 4px 0 0;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.6;
}

.ws-guide-count {
  flex-shrink: 0;
  border-radius: 999px;
  background: var(--g-soft);
  padding: 2px 8px;
  color: var(--g-muted);
  font-size: 11px;
  white-space: nowrap;
}

.ws-guide-toc {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  border: 1px solid var(--g-line);
  border-radius: 12px;
  background: var(--g-soft);
  padding: 10px;
}

.ws-guide-toc button {
  border-radius: 8px;
  background: transparent;
  padding: 5px 9px;
  color: var(--g-muted);
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.15s, color 0.15s;
}

.ws-guide-toc button:hover {
  background: var(--g-code);
  color: var(--g-text);
}

.ws-guide-section {
  scroll-margin-top: 12px;
  border: 1px solid var(--g-line);
  border-radius: 12px;
  padding: 14px 16px;
}

.ws-guide-section h4 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
}

.ws-guide-p {
  margin: 6px 0 0;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.65;
}

.ws-guide-label {
  margin-top: 14px;
  color: var(--g-text);
  font-size: 12px;
  font-weight: 600;
}

.ws-guide-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 6px;
}

.ws-guide-row {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.65;
}

.ws-guide-dot {
  margin-top: 7px;
  width: 4px;
  height: 4px;
  flex-shrink: 0;
  border-radius: 999px;
  background: var(--g-faint);
}

.ws-guide-steps {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: 8px;
}

.ws-guide-step {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.65;
}

.ws-guide-num {
  display: grid;
  width: 18px;
  height: 18px;
  flex-shrink: 0;
  place-items: center;
  border: 1px solid var(--g-line);
  border-radius: 999px;
  background: var(--g-soft);
  color: var(--g-text);
  font-size: 10px;
  font-weight: 600;
  line-height: 1;
}

.ws-guide-kv-list {
  margin-top: 6px;
  border: 1px solid var(--g-line);
  border-radius: 10px;
  overflow: hidden;
}

.ws-guide-kv {
  display: grid;
  grid-template-columns: minmax(98px, 136px) minmax(0, 1fr);
  gap: 10px;
  align-items: start;
  border-bottom: 1px solid var(--g-line);
  padding: 8px 10px;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.65;
}

.ws-guide-kv:last-child {
  border-bottom: 0;
}

.ws-guide-k {
  color: var(--g-text);
  font-weight: 500;
}

.ws-guide-strong {
  color: var(--g-text);
  font-weight: 500;
}

.ws-guide-2col {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-top: 10px;
}

.ws-guide-card {
  border: 1px solid var(--g-line);
  border-radius: 10px;
  background: var(--g-soft);
  padding: 9px 10px;
}

.ws-guide-card-title {
  color: var(--g-text);
  font-size: 11px;
  font-weight: 500;
}

.ws-guide-note {
  margin-top: 8px;
  border-radius: 9px;
  background: var(--g-warn-bg);
  padding: 8px 10px;
  color: var(--g-warn);
  font-size: 11px;
  line-height: 1.65;
}

.ws-guide-tip {
  background: var(--g-accent-bg);
  color: var(--g-accent);
}

.ws-guide-code {
  border-radius: 4px;
  background: var(--g-code);
  padding: 1px 4px;
  color: var(--g-text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  font-size: 11px;
  word-break: break-word;
}

.ws-guide-pre {
  margin: 6px 0 0;
  border: 1px solid var(--g-line);
  border-radius: 9px;
  background: var(--g-soft);
  padding: 9px 11px;
  overflow-x: auto;
  color: var(--g-text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  font-size: 11px;
  line-height: 1.65;
  white-space: pre-wrap;
}

@media (max-width: 640px) {
  .ws-guide-kv {
    grid-template-columns: 1fr;
    gap: 2px;
  }

  .ws-guide-2col {
    grid-template-columns: 1fr;
  }
}
</style>
