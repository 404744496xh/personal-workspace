<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{
  query?: string
}>()

const emit = defineEmits<{
  clearQuery: []
}>()

interface GuideSection {
  id: string
  title: string
  summary: string
  keywords: string
}

const SECTIONS: GuideSection[] = [
  {
    id: 'start',
    title: '快速开始与设置',
    summary: '导航、全局搜索、设置保存规则与快捷键',
    keywords: '快速开始 概览 导航 侧栏 设置 保存 主题 深色 全局搜索 快捷键 项目卡片 按钮 界面 首屏'
  },
  {
    id: 'home',
    title: '概览',
    summary: '日历趋势、项目筛选、到期汇总与待办统计',
    keywords: '概览 首屏 日历 月 周 年 趋势 统计 进行中 到期 逾期 今天 快逾期 项目筛选 待办统计 连续 完成率 AI 报告'
  },
  {
    id: 'todos',
    title: '待办',
    summary: '新建、循环任务、筛选视图、批量操作与粘贴导入',
    keywords: '待办 优先级 截止日期 循环任务 重复 完成 不用处理 置顶 来源 Agent 分组 视图 列表 排序 CSV 导出 粘贴导入 AI 识别 批量 姓名 记录人'
  },
  {
    id: 'projects',
    title: '项目与环境',
    summary: '状态时间线、模块标签、环境 URL / 变量 / 鉴权与关联仓库',
    keywords: '项目 状态 时间线 归档 维护中 标签 模块 环境 URL 变量 鉴权 默认鉴权 自动登录 Token 仓库 Git AGENTS Wiki Skill 项目卡片 Swagger 不参与汇报'
  },
  {
    id: 'notebook',
    title: '笔记',
    summary: '学习笔记与学习图：文件夹树、本地文件夹、多标签与导入导出',
    keywords: '笔记 学习笔记 学习图 文件夹 文件夹树 本地文件夹 本地 授权 多标签 标签页 导入 导出 ZIP Markdown Excalidraw 图片 附件 拖拽 排序 删除文件夹'
  },
  {
    id: 'notes',
    title: '文档与图',
    summary: '应用文档与 Excalidraw 图：模板、AI、内嵌图与附件',
    keywords: '文档 应用文档 Markdown Vditor 模板 大纲 AI 摘要 AI 修改 Excalidraw 内嵌 代码块 预览 编辑 附件 查找替换 图 归档项目 关联待办'
  },
  {
    id: 'commands',
    title: '快捷命令',
    summary: '命令片段、分类与标签、按项目筛选复制',
    keywords: '快捷命令 命令 片段 分类 标签 复制 关联项目 搜索'
  },
  {
    id: 'api',
    title: 'API 调试',
    summary: '请求编辑、认证与 Token、Swagger 同步、JSON 工具与 AI 助手',
    keywords: 'API 调试 请求 响应 环境变量 baseUrl 鉴权 认证 Bearer Basic API Key 自动获取 Token 刷新 登录 Swagger OpenAPI cURL FormData 文件 分组 排序 最近使用 更新时间 历史 查找 下载 放大 分隔条 窄屏 快捷键 AI 助手 对话 请求体 响应 排查 文档 字段树 Markdown 示例 Enum 必填 路径参数 表格 JSON 工具'
  },
  {
    id: 'tools',
    title: '工具箱',
    summary: '浏览器本地运行的 JSON、Diff、编码、哈希等常用工具与本机截图 OCR',
    keywords: '工具箱 JSON 对比 Base64 URL JWT 哈希 HMAC UUID 随机密码 RSA OpenSSL SSH ssh-keygen GitHub 公钥 私钥 密钥 Diff 正则 文本整理 命名转换 时间戳 URL 解析 颜色 本地 JSON 工作台 截图 OCR 文字识别 图片转文字'
  },
  {
    id: 'skills',
    title: 'Skill、AGENTS 与项目 Wiki',
    summary: 'Skill 包、项目约定与项目 Wiki 的生成和更新',
    keywords: 'Skill SKILL.md ZIP 导入 导出 repo-wiki archify AGENTS.md 项目 Wiki 架构 流程 状态 生成 增量 中断 重试 新窗口 大纲 本地文件夹'
  },
  {
    id: 'reports',
    title: 'AI 报告',
    summary: '周报 / 月报 / 年终总结、模板口径与定时生成',
    keywords: 'AI 报告 周报 月报 年终总结 模板 自动生成 定时 最后工作日 负责人 团队 通用写作要求 项目汇总 关联待办'
  },
  {
    id: 'vault',
    title: '保险箱',
    summary: '主密码、本地加密条目与加密备份',
    keywords: '保险箱 主密码 密码 密钥 AES-256-GCM 分类 预设 剪贴板 锁定 解锁 备份 恢复 本地加密 迁移'
  },
  {
    id: 'backup',
    title: '备份与恢复',
    summary: 'ZIP 导入导出、服务器快照与自动备份',
    keywords: '备份 恢复 ZIP 快照 自动备份 合并 覆盖 导入 导出 保留份数 本地文件夹 笔记 模板'
  },
  {
    id: 'account',
    title: '账号、令牌与 MCP',
    summary: '资料与头像、密码、个人访问令牌与 MCP 接入',
    keywords: '账号 头像 密码 令牌 token pat 个人访问令牌 MCP 客户端 Bearer 工具 权限 吊销 管理后台 退出'
  }
]

const SECTION_NUMBERS = new Map(SECTIONS.map((item, index) => [item.id, String(index + 1).padStart(2, '0')]))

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
  return SECTIONS.filter((item) =>
    `${item.title} ${item.summary} ${item.keywords}`.toLowerCase().includes(term.value))
})
const noMatch = computed(() => Boolean(term.value) && sections.value.length === 0)

const root = ref<HTMLElement | null>(null)
const sideEl = ref<HTMLElement | null>(null)
const tocEl = ref<HTMLElement | null>(null)
const active = ref(SECTIONS[0]?.id ?? '')
const atTop = ref(true)

let scrollParent: HTMLElement | null = null
let frame = 0

function findScrollParent(node: HTMLElement | null): HTMLElement | null {
  let current = node?.parentElement ?? null
  while (current) {
    const style = getComputedStyle(current)
    if (/(auto|scroll)/.test(style.overflowY)) return current
    current = current.parentElement
  }
  return null
}

function sectionNumber(id: string): string {
  return SECTION_NUMBERS.get(id) ?? ''
}

// 单列窄屏时目录变成横向粘性条，需要把它的高度算进跳转偏移
function jumpOffset(): number {
  const side = sideEl.value
  if (side && getComputedStyle(side).flexDirection === 'row') return side.offsetHeight + 8
  return 8
}

function centerTocItem(id: string): void {
  const nav = tocEl.value
  if (!nav || nav.scrollWidth <= nav.clientWidth + 1) return
  const button = nav.querySelector<HTMLElement>(`[data-toc="${id}"]`)
  if (!button) return
  const navRect = nav.getBoundingClientRect()
  const buttonRect = button.getBoundingClientRect()
  const left = nav.scrollLeft + buttonRect.left - navRect.left - (nav.clientWidth - buttonRect.width) / 2
  nav.scrollTo({ left: Math.max(left, 0), behavior: 'smooth' })
}

function updateActive(): void {
  const list = sections.value
  if (!list.length) {
    active.value = ''
    return
  }
  const parent = scrollParent
  if (!parent) return
  const top = parent.getBoundingClientRect().top
  const threshold = top + jumpOffset() + 72
  let current = list[0]?.id ?? ''
  for (const item of list) {
    const el = document.getElementById(`ws-guide-${item.id}`)
    if (!el) continue
    if (el.getBoundingClientRect().top <= threshold) current = item.id
    else break
  }
  if (parent.scrollTop + parent.clientHeight >= parent.scrollHeight - 8) {
    current = list[list.length - 1]?.id ?? current
  }
  const changed = current !== active.value
  active.value = current
  atTop.value = parent.scrollTop < 160
  if (changed) centerTocItem(current)
}

function onScroll(): void {
  if (frame) return
  frame = requestAnimationFrame(() => {
    frame = 0
    updateActive()
  })
}

function jump(id: string): void {
  const el = document.getElementById(`ws-guide-${id}`)
  if (!el) return
  active.value = id
  centerTocItem(id)
  const parent = scrollParent
  if (!parent) {
    el.scrollIntoView({ behavior: 'smooth', block: 'start' })
    return
  }
  const top = el.getBoundingClientRect().top - parent.getBoundingClientRect().top + parent.scrollTop - jumpOffset()
  parent.scrollTo({ top: Math.max(top, 0), behavior: 'smooth' })
}

function backToTop(): void {
  if (scrollParent) {
    scrollParent.scrollTo({ top: 0, behavior: 'smooth' })
    return
  }
  root.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

watch(sections, (list) => {
  if (!list.some((item) => item.id === active.value)) {
    active.value = list[0]?.id ?? ''
  }
  void nextTick(() => {
    updateActive()
    centerTocItem(active.value)
  })
})

onMounted(() => {
  scrollParent = findScrollParent(root.value)
  scrollParent?.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('resize', onScroll, { passive: true })
  void nextTick(updateActive)
})

onBeforeUnmount(() => {
  scrollParent?.removeEventListener('scroll', onScroll)
  window.removeEventListener('resize', onScroll)
  if (frame) cancelAnimationFrame(frame)
})
</script>

<template>
  <div ref="root" class="ws-guide">
    <header class="ws-guide-hero">
      <div class="ws-guide-hero-main">
        <span class="ws-guide-hero-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v15H6.5A2.5 2.5 0 0 0 4 20V5.5Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
            <path d="M11 3h3.5A2.5 2.5 0 0 1 17 5.5V20a2.5 2.5 0 0 0-2.5-2H11" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
            <path d="M7 7h1.5M7 10h1.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
          </svg>
        </span>
        <div class="min-w-0">
          <h3 class="ws-guide-title">使用手册</h3>
          <p class="ws-guide-sub">
            按模块整理工作台的常用操作与配置口径。左侧目录可直接跳转，顶部搜索框可搜索设置项和本手册章节。
          </p>
        </div>
      </div>
      <span class="ws-guide-count">{{ sections.length }} / {{ SECTIONS.length }} 节</span>
    </header>

    <div v-if="noMatch" class="ws-guide-empty">
      <p class="ws-guide-empty-title">没有找到与「{{ term }}」相关的手册章节</p>
      <p class="ws-guide-empty-sub">可以换个关键词，或清除搜索查看全部章节。</p>
      <button type="button" @click="emit('clearQuery')">清除搜索</button>
    </div>

    <div v-else class="ws-guide-body">
      <aside ref="sideEl" class="ws-guide-side">
        <nav ref="tocEl" class="ws-guide-toc" aria-label="使用手册目录">
          <div class="ws-guide-toc-label">目录</div>
          <button
            v-for="item in sections"
            :key="item.id"
            type="button"
            :data-toc="item.id"
            :class="{ active: active === item.id }"
            :aria-current="active === item.id ? 'location' : undefined"
            :title="item.title"
            @click="jump(item.id)"
          >
            <span class="ws-guide-toc-num">{{ sectionNumber(item.id) }}</span>
            <span class="ws-guide-toc-title">{{ item.title }}</span>
          </button>
        </nav>
        <button v-if="!atTop" type="button" class="ws-guide-topbtn" @click="backToTop">
          <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M8 12.5V3.5M4.5 7L8 3.5 11.5 7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
          回到顶部
        </button>
      </aside>

      <div class="ws-guide-main">
        <section
          v-for="item in sections"
          :id="`ws-guide-${item.id}`"
          :key="item.id"
          class="ws-guide-section"
        >
          <header class="ws-guide-section-head">
            <span class="ws-guide-badge">{{ sectionNumber(item.id) }}</span>
            <div class="min-w-0">
              <h4>{{ item.title }}</h4>
              <p class="ws-guide-section-summary">{{ item.summary }}</p>
            </div>
          </header>

          <template v-if="item.id === 'start'">
            <p class="ws-guide-p">
              左侧导航按业务模块组织：概览（点击左上角应用名回到首屏）、待办、项目、笔记、命令、API、文档、报告；
              工具箱固定在侧栏底部图标区，与设置、深浅主题切换组成圆角工具条。Skill 管理在「设置 → Skill」中。
              数据按账号隔离，换浏览器或清理浏览器缓存前建议先做备份。
            </p>

            <div class="ws-guide-label">全局搜索</div>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p>搜索范围包含项目、待办、文档、图（含学习笔记与学习图）、快捷命令和 API 请求；点击命中项会跳到对应模块并带入定位，不修改数据。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p>快捷键：<kbd class="ws-guide-key">Ctrl/⌘ + K</kbd> 打开全局搜索，<kbd class="ws-guide-key">/</kbd> 聚焦当前页搜索，<kbd class="ws-guide-key">?</kbd> 打开快捷键面板。</p>
              </div>
            </div>

            <div class="ws-guide-label">设置页的使用方式</div>
            <div class="ws-guide-kv-list">
              <div class="ws-guide-kv">
                <span class="ws-guide-k">右上角保存</span>
                <span>保存快捷键、AI 设置、报告设置和自动备份等表单配置；快捷键保存后需要按提示刷新页面才生效。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">立即生效</span>
                <span>导航排序 / 隐藏、项目卡片按钮、保险箱、账号资料与令牌修改会立即生效，不需要点「保存」。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">搜索</span>
                <span>顶部搜索框同时搜索设置分类和本手册章节；搜索时具体设置项在前，手册匹配章节排在最后。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">导航</span>
                <span>可以直接在左侧栏拖动模块排序；也可以在「设置 → 导航」上下移动或隐藏，至少保留一个模块显示。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">项目卡片</span>
                <span>设置卡片右上角快捷按钮的顺序与显隐；每张卡片最多直接显示 6 个按钮（含固定显示在最后的删除按钮），右键菜单仍列出全部操作。API 调试按钮只在项目关联了 API 请求时显示。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">快捷键</span>
                <span>
                  默认 <kbd class="ws-guide-key">z+d+v</kbd> 折叠 / 展开侧栏与工具区，<kbd class="ws-guide-key">n+t</kbd> 快速新建待办，
                  <kbd class="ws-guide-key">s+s</kbd> 聚焦全局搜索，<kbd class="ws-guide-key">[</kbd> / <kbd class="ws-guide-key">]</kbd> 切换上一个 / 下一个侧栏模块（跳过已隐藏模块）；
                  以上均可在「设置 → 快捷键」中自定义。按顺序连续按下、间隔不超过 1.5 秒；焦点在输入框或编辑器时不触发。
                </span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">AI 设置</span>
                <span>可配置最多 10 个 OpenAI 兼容模型并选当前使用模型，还能为报告生成、待办 AI 导入、笔记 AI 修改 / 摘要、项目 Wiki、API 助手分别指定模型（未指定跟随当前模型）；每个模型可单独「测试连接」；生成报告时可临时切换本次使用的模型。文档 AI 摘要 / 修改、报告和项目 Wiki 生成依赖这里。</span>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'home'">
            <p class="ws-guide-p">
              概览把日历、项目卡片、到期、进行中和统计放在一页；在「项目」卡片点击项目或「未分类」筛选后，整页内容会一起联动，筛选选择会记住。
            </p>
            <div class="ws-guide-kv-list">
              <div class="ws-guide-kv">
                <span class="ws-guide-k">日历与趋势</span>
                <span>支持月 / 周 / 年视图、上一页 / 下一页与「今天」回到当前周期；趋势图统计新增、完成、不用处理数量。点击日历中的某一天可查看当天明细，并可在该天「补记待办」。新增只统计手动创建，不含循环任务自动生成。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">AI 报告入口</span>
                <span>日历右上角提供「AI 周报 / 月报 / 年终总结」和周期选择：可快捷选择当前或上一周期，也可自定义起止日期；同一周期重复生成会更新同名报告文档。配置多个模型时可切换本次使用的模型。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">到期</span>
                <span>汇总逾期 / 今天 / 3 天内的待办数量，点击跳到待办对应筛选；右侧显示最近一条到期待办。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">进行中</span>
                <span>逾期 / 今天优先排序，可直接勾选完成；点击条目跳到待办页并带入项目上下文；条数较多时只显示前一部分，其余在待办页查看。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">统计卡片</span>
                <span>未完成（含今日新增）、快逾期（无截止日期创建超过 7 天，或有截止日期在 3 天内）、不用处理数量；点击卡片跳到待办对应筛选。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">项目</span>
                <span>列出各项目与状态；点击项目切换概览筛选（可多选），点「全部」恢复，行末按钮直接打开项目页；点击「未分类」只看未归项目的待办。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">待办统计</span>
                <span>按发生时间统计新增 / 完成 / 不用处理并区分人工与 Agent 记录；显示连续完成天数、记录天数、单天最多与完成率，近 12 个月趋势可按系列显示 / 隐藏，按项目统计可逐项点击查看。</span>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'todos'">
            <p class="ws-guide-p">
              待办按项目与标签整理；列表、筛选和分组视图都支持保存为视图。
            </p>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">新建：</span>点击新建，或使用快捷键 <kbd class="ws-guide-key">n+t</kbd>。可填标题、详情、优先级（高 / 中 / 低）、项目、标签（模块）、截止日期、重复规则、姓名和创建时间。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">循环任务：</span>按每天 / 每周 / 每月 / 每年自动生成下一条；系统生成条目标有「Loop / 自动生成」标记，手动创建与 Agent 记录来源可在筛选中区分。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">完成与不用处理：</span>勾选即完成，可标记「不用处理」而非删除；需要找回时把状态筛选切到「已完成」或「不用处理」，可恢复或重新打开。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">批量操作：</span>多选后可批量设为高 / 中 / 低优先级、移动到其他项目或标签、导出所选 CSV；右键单条可编辑或调整状态。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">筛选和视图：</span>支持关键词（标题、详情、姓名、项目）、状态、优先级、来源、项目、标签、项目状态、截止日期及完成 / 不用处理时间筛选，并可切换排序字段与方向、列表 / 分组视图；常用筛选可「保存当前筛选」为视图，也可导出当前视图 CSV。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">粘贴导入：</span>点工具栏「粘贴导入」或「更多操作 → 粘贴导入待办」，粘贴表格文本（制表符、竖线、逗号等分隔，最多 500 行），按列规则识别项目、标签、待办、创建时间、姓名；项目只匹配已有项目，标签可复用或新建。识别不了可点「AI 识别」按语义分批解析（失败自动重试），结果可逐格编辑后再确认导入。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">概览联动：</span>概览页日历、待办统计、到期汇总和项目卡片都可点击跳转到待办并应用对应筛选；待办标题旁可查看关联文档 / 图。</p>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'projects'">
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">项目卡片：</span>点击卡片编辑项目；右上角快捷按钮可在设置中配置；右键菜单提供查看待办、文档、关联命令、API、项目 Wiki、Git 历史、AGENTS.md、Skill 等入口。「API 调试」按钮只在项目已有 API 请求时出现，右键菜单始终保留入口。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">状态与时间线：</span>项目状态为未开始、开发中、测试中、已上线、维护中、已归档；已上线与维护中都属于进行中。每次切换状态会追加一段阶段时间线，可编辑每段开始日期，误操作可删除阶段回退。已归档项目默认折叠，可展开查看；已归档和勾选「不参与汇报」的项目不进入周报 / 月报 / 年终总结。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">标签与模块：</span>模块也是待办、文档、图上的分类标签，最多 20 个；重命名模块会同步更新该项目下待办 / 文档 / 图中的标签。项目标签用于项目卡片的轻量标记，最多 10 个。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">仓库与本地同步：</span>可关联多个代码仓库（平台、默认分支、本地文件夹）；项目卡片的「Git 历史」可从本地仓库同步提交；「AGENTS.md」按项目编辑项目约定；「关联 Skill」管理项目使用的 Skill 包。项目编辑里还可填写「Swagger 同步地址」，供 API 页导入 Swagger 时自动带入。</p>
              </div>
            </div>

            <div class="ws-guide-label">环境 URL、变量与默认鉴权（重点）</div>
            <p class="ws-guide-p">
              在「项目 → 编辑 → 环境 URL」中维护开发 / 测试 / 生产等环境。每个环境包含 URL、变量和默认鉴权，API 调试与 Swagger 导入都按所选环境解析。
            </p>
            <div class="ws-guide-kv-list">
              <div class="ws-guide-kv">
                <span class="ws-guide-k">环境 URL</span>
                <span>例如开发环境 <code class="ws-guide-code">http://127.0.0.1:8000</code>，测试 / 生产填对应域名。API 请求写相对路径 <code class="ws-guide-code">/api/users/</code> 或 <code class="ws-guide-code">{{ hint('baseUrl') }}/api/users/</code> 时会拼上当前环境 URL。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">环境变量</span>
                <span>点环境卡片上的「变量」添加键值，最多 50 个；API 请求 URL、参数、请求头、Body、FormData 和认证字段里都可用 <code class="ws-guide-code">{{ hint('变量名') }}</code> 引用。<code class="ws-guide-code">baseUrl</code> 自动等于环境 URL，也可被同名变量覆盖。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">默认鉴权</span>
                <span>点环境卡片上的「鉴权」选择 无 / Bearer Token / Basic Auth / API Key。Bearer 可启用「自动获取 / 刷新 Token」，凭证字段同样支持变量引用。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">使用建议</span>
                <span>每个环境使用独立账号：在变量中加入 <code class="ws-guide-code">username</code>、<code class="ws-guide-code">password</code>（或 token）；不要把正式环境线上密码写进代码或共享文档。</span>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'notebook'">
            <p class="ws-guide-p">
              「笔记」是学习笔记与学习图的独立入口，用真正的文件夹树整理；学习笔记 / 学习图不含项目、标签、待办属性，编辑器中也不显示这些入口。
            </p>

            <div class="ws-guide-label">文件夹树与多标签</div>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">文件夹树：</span>支持嵌套文件夹、拖拽移动、右键新建 / 重命名 / 删除；拖拽根节点排序会记住顺序。删除文件夹时，其中的笔记和图自动移到上一级，不删除内容。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">新建与筛选：</span>点「新建」可新建笔记、图或文件夹；搜索与类型筛选（全部 / 文档 / 图）同时覆盖云端内容与已关联的本地文件夹；桌面端可收起笔记树并记住状态。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">多标签：</span>点击树节点在右侧多标签打开笔记或图，关闭标签不影响已保存内容；切换到其他模块再回来会保留已打开的标签。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">编辑器：</span>云端笔记复用文档编辑器（Markdown、查找替换、模板、AI 修改 / 摘要、内嵌 Excalidraw、右侧大纲）；学习图使用 Excalidraw 编辑器。</p>
              </div>
            </div>

            <div class="ws-guide-label">关联本地文件夹</div>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">打开：</span>在支持 File System Access API 的浏览器（Chrome / Edge）中可打开并关联本地文件夹；只加载 <code class="ws-guide-code">.md</code> / <code class="ws-guide-code">.markdown</code> / <code class="ws-guide-code">.excalidraw</code> 文件并直接写回原文件，其他文件忽略。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">同树使用：</span>本地文件夹根节点带「本地」标记，与云端文件夹同层显示在同一棵树；本地文件与云端内容共用标签页与编辑器；关联句柄保存在浏览器 IndexedDB，刷新或下次进入自动恢复。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">权限与取消：</span>权限失效时根节点显示「需授权」，点「恢复访问权限」重新授权；可在根节点菜单「去掉关联（不删除本地文件）」或切换本地文件夹。</p>
              </div>
            </div>

            <div class="ws-guide-label">导入导出</div>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">云端：</span>导入 / 导出 Markdown、Excalidraw 与 ZIP；ZIP 保留文件夹树、忽略其他文件，Markdown 引用的图片转为附件保存；导出时图片随包并改写为相对链接。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">本地文件夹：</span>支持导出 ZIP 或单文件（单文件 Markdown 会把图片内联为 data URI；ZIP 保留目录树与引用图片的相对路径）；也支持导入 Markdown / Excalidraw / ZIP，保留相对路径并跳过已有文件不覆盖。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">互通：</span>本地导出的 ZIP 可直接导入云端；备份中勾选「同时导出关联的本地文件夹」后，恢复时会还原为云端文件夹。</p>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'notes'">
            <p class="ws-guide-p">
              「文档」页只放应用文档与 Excalidraw 图；学习笔记与学习图在「笔记」页，两边分开存储。
            </p>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">统一列表：</span>应用文档和图放在同一列表，可按关键词、项目、标签、关联待办和类型（文档 / 图）筛选；归档项目的文档默认隐藏，可在筛选栏切换显示；按项目筛选时可选择是否包含该项目标签与待办关联的文档。右上角「新建」下拉可新建文档或图，「更多操作」可管理文档模板。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">文档编辑：</span>使用 Markdown（Vditor）；文档属性可关联项目、标签和待办，支持文档模板、图片 / 附件上传、AI 摘要、AI 修改（按修改意见改写正文）、查找替换（<kbd class="ws-guide-key">Ctrl/⌘ + F</kbd>）、右侧大纲（可收起 / 展开）；右键可复制标题 / 摘要或导出 Markdown。AI 功能依赖「设置 → AI 设置」中配置的模型。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">图：</span>图是 Excalidraw 场景，可关联项目、标签和待办；保存后会导出 SVG 预览用于文档内嵌；列表中的图卡片可直接打开编辑。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">文档内嵌图：</span>在正文中插入 <code class="ws-guide-code">excalidraw</code> 代码块，内容写已保存图的 <code class="ws-guide-code">name</code>（UUID）或精确标题，渲染为只读预览，点击可打开编辑器，块上「源码」可回到代码；也可以直接粘贴以 <code class="ws-guide-code">{</code> 开头的 <code class="ws-guide-code">.excalidraw</code> JSON（仅内嵌渲染，不关联图）。编辑 / 保存原图后文档内预览会刷新。</p>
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
                <p><span class="ws-guide-strong">附件：</span>文档图片和附件由服务端对象存储保存，按账号鉴权；上传失败会在页面提示，不影响正文保存。</p>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'commands'">
            <p class="ws-guide-p">保存常用命令片段，点击即可复制。</p>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">字段与筛选：</span>可设置标题、命令内容、备注、分类、标签和关联项目；命令页支持关键词搜索，并按分类、项目筛选，点击命令卡片复制内容。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">项目入口：</span>项目卡片如果有该项目的命令，会显示「去命令 / 查看关联命令」入口；右键项目也可以进入并带入项目筛选。</p>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'api'">
            <p class="ws-guide-p">
              入口：左侧「API」，或项目卡片的「API 调试 / 右键 → 查看 API 请求」。在项目内进入时会自动带入项目筛选和项目上下文；搜索与筛选分开，历史页签支持按状态码筛选。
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
                <p><span class="ws-guide-strong">配置参数 / 请求头 / 请求体 / 认证</span>：参数和请求头只有勾选且名非空才发送；请求体会按类型处理；发送前会校验必填项。</p>
              </div>
              <div class="ws-guide-step">
                <span class="ws-guide-num">4</span>
                <p><span class="ws-guide-strong">保存并发送</span>：保存只保存请求配置；发送走工作台后端代理（绕过浏览器 CORS，不携带工作台登录 Cookie）。仅支持 http / https，超时 30 秒，响应体最多返回 2MB，超出会标记「已截断」。切换接口会保留当前页签。</p>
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
                <span>不自动附加认证信息；需要时也可以手动写在请求头 / 查询参数里。</span>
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
              <strong class="ws-guide-note-title">提示：</strong>请求认证页的「认证」标签上会显示当前认证来源（如「环境·Bearer」）。如果某个接口不需要鉴权，把该请求的认证改成「无」即可，不会影响其他请求。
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
                <span>相对路径按环境 URL 拼接（如 <code class="ws-guide-code">/api/users/login/</code>），也可写完整 http / https 地址。</span>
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
                <p>点环境卡片「变量」，添加 <code class="ws-guide-code">username</code>、<code class="ws-guide-code">password</code> 并按环境填入各自账号；登录 / 刷新请求体里引用的其他变量也在这里定义。</p>
              </div>
              <div class="ws-guide-step">
                <span class="ws-guide-num">4</span>
                <p>请求的「认证」保持「跟随环境」即可。切换环境就会使用对应环境的账号和自动登录配置。</p>
              </div>
            </div>
            <div class="ws-guide-tip ws-guide-note">
              <strong class="ws-guide-note-title">工作机制：</strong>发送前检查 Token 缓存（浏览器按项目 + 环境存 localStorage，MCP 进程内缓存）；JWT 带过期时间时会在快过期前自动刷新。刷新失败或过期会重新登录；业务请求返回 401 时自动刷新 / 登录并重试一次。环境变量或鉴权配置变化后缓存自动失效。登录 / 刷新请求使用后端代理发送，不写入发送历史。请求认证页可点「清除缓存 Token」强制下次重新登录。
            </div>
            <div class="ws-guide-tip ws-guide-note">
              <strong class="ws-guide-note-title">示例：</strong>以纳诺培训系统为例，登录地址 <code class="ws-guide-code">/api/users/login/</code>、Token 字段 <code class="ws-guide-code">access</code>、Refresh 字段 <code class="ws-guide-code">refresh</code>、刷新地址 <code class="ws-guide-code">/api/token/refresh/</code>；各环境的账号密码放在环境变量里。请只在获得授权时访问测试 / 正式环境，默认先用本地开发环境验证。
            </div>

            <div class="ws-guide-label">4. 路径参数、分组与 Body</div>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">路径参数：</span>URL 中写 <code class="ws-guide-code">{id}</code> 这类占位符时，路径参数区会自动列出对应参数行，填写后在发送时替换；必填路径参数缺失会拦截并提示。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">分组：</span>关联项目后可填写分组（最多 32 字）；侧栏默认按分组折叠展示，可点筛选栏右侧按钮在分类视图和列表视图间切换（选择会记住）。排序默认按「Swagger 顺序」（同步标记中新增在前、已更新其次，同层与分组按文档出现顺序，手动创建请求排后），也可用排序按钮切换「最近使用」或「更新时间（新→旧 / 旧→新）」（排序方式也会记住）；项目筛选与搜索框内右侧的方法筛选也会记住，方法可选 GET / POST / PUT / PATCH / DELETE / HEAD / OPTIONS；搜索也会匹配分组名。</p>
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

            <div class="ws-guide-label">5. 必填校验与 JSON 工具</div>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">必填校验：</span>「文档」标签中标红 <code class="ws-guide-code">*</code> 的必填字段会在发送前校验：路径参数、查询参数、请求头、JSON 请求体必填字段、FormData 文本字段与必填文件；缺项会列出具体字段名并拦截发送，非法 JSON 也会拦截。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">JSON 表格：</span>JSON Body 支持「源码 / 表格」切换；表格按接口文档的字段树列出字段、类型与说明，可展开嵌套对象 / 数组并增删数组项，留空字段不写入请求体；切回源码可查看或继续编辑。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">JSON 工具：</span>请求体与响应体的工具栏都有「JSON 工具」，可在侧边格式化、压缩、树视图查看并写回（响应可「设为请求体」）；也可在工具箱 JSON 工作台中打开联动编辑并回写。</p>
              </div>
            </div>

            <div class="ws-guide-label">6. 响应查看与布局</div>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">响应信息：</span>响应区在发起请求后才显示，可收起 / 展开；顶部显示状态码 / 状态文本、耗时、大小和 Content-Type；可切换 Body / Headers、原始 / 美化，支持复制；JSON 响应带行号、颜色与括号配对高亮。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">查找：</span>点「查找」或按 <kbd class="ws-guide-key">Ctrl/⌘ + F</kbd>，输入关键词后高亮匹配；<kbd class="ws-guide-key">Enter</kbd> 下一个、<kbd class="ws-guide-key">Shift + Enter</kbd> 上一个、<kbd class="ws-guide-key">Esc</kbd> 关闭。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">下载：</span>「下载」保存文本响应或二进制响应；文件名优先取响应头 Content-Disposition，缺少时按 URL 与 Content-Type 补全扩展名（xlsx / xls / docx / pptx / pdf / zip 等）。二进制（Excel、图片、PDF、压缩包等）不显示文本预览，只显示大小 / 类型、建议文件名和下载按钮；响应体超过 2MB 会截断并提示下载文件可能不完整。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">字段说明：</span>接口来自 Swagger 时，响应区可打开「字段说明」查看字段树、类型、必填与 Markdown 说明；弹窗可「置顶」，置顶后点击窗口外不自动关闭。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">放大空间：</span>请求区 / 响应区都有「放大 / 还原」按钮，可让对应区域占满右侧；请求 / 响应之间有可拖动分隔条，拖动分配高度，双击分隔条恢复自动比例；发送成功后不会自动放大响应区，仍保持请求与响应并排显示。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">窄屏 / 分屏窗口：</span>宽度不足时左侧请求列表收进顶部「请求列表」抽屉，右侧改为「编辑请求 / 查看响应」两个标签独立占满；发送请求或出现本地错误会自动切到响应。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">快捷键：</span><kbd class="ws-guide-key">Ctrl/⌘ + Enter</kbd> 发送，<kbd class="ws-guide-key">Ctrl/⌘ + S</kbd> 保存，<kbd class="ws-guide-key">Ctrl/⌘ + F</kbd> 在响应中查找。</p>
              </div>
            </div>

            <div class="ws-guide-label">7. 发送历史</div>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p>每次真实发送成功或失败都会记录，侧栏切换「历史」查看；每个用户只保留最近 100 条，自动登录 / 刷新请求不记录；支持按项目与状态码筛选。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p>点击历史可恢复到编辑器（标题、项目、环境、URL、参数、请求头、Body、认证等），恢复后作为新请求编辑 / 保存，不会自动覆盖原保存请求；文件字段需重新选择。右键可删除单条，列表上方可清空全部。</p>
              </div>
            </div>

            <div class="ws-guide-label">8. cURL 与 Swagger / OpenAPI 导入</div>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">cURL：</span>点侧栏「新建」菜单里的「导入 cURL」，粘贴以 curl 开头的命令，解析方法、URL、查询参数、请求头、JSON / 文本 / 表单请求体以及 Bearer / Basic 认证并填入编辑器；文件字段只解析文件名，发送前需重新选文件。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">Swagger / OpenAPI：</span>点侧栏「新建」菜单里的「导入 Swagger」，选项目和环境，可从地址或本地 JSON 文件导入（OpenAPI 3.x / Swagger 2.0 JSON，最大 5MB）。项目编辑里可保存 Swagger 同步地址，下次打开弹窗自动带入，选项目后直接点「导入 / 同步」即可。接口路径保存为相对路径（保留原始尾斜杠），按当前环境 URL 拼接；<code class="ws-guide-code">tags[0]</code> 写入分组，multipart/form-data 或 Swagger 2 formData 转 FormData 字段，binary 标为文件字段。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">同步与去重：</span>按「方法 + 路径」匹配已有 SWAGGER 请求；勾选「同步已有接口」会更新规格字段（标题、参数、请求体、请求头、分组、FormData 字段），保留已选环境和认证设置，并移除文档中已不存在的 SWAGGER 导入接口（手动创建的请求不受影响）；只有内容真正变化的接口才会写入并排在列表前面，未变化接口计入跳过；本次更新 / 新增的接口会显示「已更新」/「新增」标记，所在分组自动展开；标记存在浏览器会话里，刷新或切换模块仍在，关闭标签页 / 新会话后消失，同一项目再次同步会替换为新一批标记；不勾选则跳过已有接口且不删除。新导入请求默认认证为「跟随环境」。导入完整文档会导入其中全部接口，只想保留核心接口时可先准备筛选后的 Swagger JSON。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">文档标签页：</span>请求区的「文档」标签按字段树展示参数、请求体和响应文档：字段名旁红色 <code class="ws-guide-code">*</code> 标必填，显示字段类型、Enum 可选值、默认值与示例，说明文字按 Markdown 渲染（行内代码、代码块、加粗、列表）；对象与数组可展开 / 收起，请求体有示例时可在「字段说明」和「示例值」间切换，响应字段说明弹窗也按同样方式展示；参数枚举值在调试表单中显示为下拉选择。</p>
              </div>
            </div>

            <div class="ws-guide-label">9. AI 助手</div>
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">入口：</span>请求区右上角「AI」按钮、Body 区的「AI 写请求体」或响应区的「AI 解释」均可打开 AI 助手面板，需要先在「设置 → AI 设置」配置可用模型。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">能做什么：</span>对话式写 / 改请求体，补全或修改参数、请求头、方法、URL，根据接口描述或文档生成请求，解释响应状态码与字段，排查失败原因，根据响应生成 TypeScript 类型等；快捷提问按钮只预填提示词，可再补充要求后发送。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">应用与脱敏：</span>AI 给出的修改以「建议修改」卡片展示，点「应用到请求」写入当前编辑区，不会自动保存，确认后需点保存。请求上下文会自动携带当前请求和最近响应，认证配置不会发送，敏感请求头 / 参数和响应头的值在发送给模型前脱敏为 <code class="ws-guide-code">***</code>；切换请求会清空当前对话。</p>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'tools'">
            <p class="ws-guide-p">
              工具箱里除「截图 OCR」会把截图发给本机工作台服务做本机 OCR 外，其余工具都在浏览器本地运行，输入内容不会上传服务器，也不写入账号数据。从侧栏底部工具箱图标进入，顶部可搜索切换工具；切换到其他模块再回来会保留当前工具输入，最近使用的工具只保存在当前浏览器。
            </p>
            <div class="ws-guide-kv-list">
              <div class="ws-guide-kv">
                <span class="ws-guide-k">JSON</span>
                <span>JSON 工作台（格式化、压缩、树视图）与 JSON 对比；JSON 工作台可与 API 调试页联动，带入请求 / 响应 JSON 并回写。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">编解码与解析</span>
                <span>Base64、URL 编解码、JWT 解码、URL 解析、时间戳转换、颜色转换。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">哈希与生成</span>
                <span>哈希 / HMAC、UUID、随机密码、RSA 密钥生成（本地生成 2048 / 3072 / 4096 位公私钥，默认 OpenSSH 格式对应 ssh-keygen / GitHub SSH 的 id_rsa 与 id_rsa.pub，可填注释，也可切 PEM 的 PKCS#8 / SPKI / PKCS#1；页面同步给出对应 ssh-keygen / OpenSSL 命令，支持复制与下载）。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">文本处理</span>
                <span>文本 Diff（按词 / 字级高亮行内改动）、正则测试、文本整理、命名转换。</span>
              </div>
              <div class="ws-guide-kv">
                <span class="ws-guide-k">截图 OCR</span>
                <span>截取屏幕（屏幕 / 窗口 / 标签页）、按 Ctrl+V 粘贴或拖入 / 选择图片，使用本机 Windows OCR 识别中英文文字，结果可编辑后复制；小尺寸截图会自动放大 2 倍再识别，图片只发到本机服务、不上传云端。</span>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'skills'">
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">Skill：</span>Skill 是带 <code class="ws-guide-code">SKILL.md</code> 的目录或 ZIP 包，可在「设置 → Skill」中导入、导出并关联项目；ZIP 包最大 32MB（单个 Skill 24MB），同名 slug 默认跳过，勾选覆盖才替换。内置 <code class="ws-guide-code">repo-wiki</code> 和 <code class="ws-guide-code">archify</code> 对所有用户只读共享，不占个人数据。MCP 的 <code class="ws-guide-code">get_skill</code> 可读取 Skill 内容。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">AGENTS.md：</span>每个项目可维护自己的 AGENTS.md，项目卡片按钮或右键进入编辑；本机版关联本地仓库路径后，可从本地同步 AGENTS 和 Skill 信息。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">项目 Wiki：</span>需先在「设置 → AI 设置」配置可用模型，并在项目 → 编辑 → 代码仓库中填写「本地文件夹」。项目卡片「项目 Wiki」入口读取本地仓库的已提交代码，生成系统总览、业务域说明、架构图、业务流程图与状态流转图等主题页面。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">更新与任务：</span>有 Git 历史时按已提交代码的变更增量更新受影响页面（工作区有未提交改动会提示，更新只包含已提交代码）；非 Git 或缺少基线时全量生成。生成在后台任务中执行，可查看进度、中断当前任务、重试失败页面、全量生成或删除页面，生成期间可关闭面板；Wiki 可在「新窗口」单独打开（不显示工作台弹窗），说明页目录沿用文档编辑器的右侧大纲。</p>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'reports'">
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">生成：</span>在概览页日历右上角生成 AI 周报 / 月报 / 年终总结；报告按项目汇总「做成了什么、推进到什么程度」，不是把待办直接罗列。生成后会保存为文档，可在报告页打开、编辑、删除。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">模板与口径：</span>在「设置 → 报告」的「基本设置 / 报告模板」页签中配置报告人姓名、团队名称、通用写作要求，以及周报 / 月报 / 年终总结模板（留空使用内置模板）；不参与汇报的项目和已归档项目会自动排除；报告统计按带时区的时间过滤。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">自动生成：</span>设置页可开启周报 / 月报 / 年终总结定时生成（按服务器时区）：周报选星期，月报可选某天、最后一天或最后一个工作日，年终选月、日和时间；到点后当天可补跑，生成同标题文档。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">关联待办：</span>自动生成可关联到具体待办（下拉只列未完成待办），留空则自动匹配同名待办；第一次使用需保存一次设置，定时任务才会记录执行账号；生成完成后会把关联待办标记为完成。</p>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'vault'">
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">启用与主密码：</span>在「设置 → 保险箱」设置主密码后启用。密码和密钥在浏览器本地用主密码派生密钥并以 AES-256-GCM 加密，主密码不上传，服务端只存密文。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">解锁方式：</span>主密码任意非空即可（不做强度校验，无法找回）；解锁一次后本次页面会话内免重复输入，刷新页面、关闭标签或点「锁定」后需重新输入。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">条目与操作：</span>支持分类与多种预设（登录密码、API Key、SSH、数据库、服务器、支付、恢复码等，含高德地图、AI 服务商等预设）；可搜索、显示、复制（复制 30 秒后自动清除剪贴板）、生成强密码、更改主密码。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">备份与恢复：</span>支持导出加密备份与从备份恢复；恢复需要原主密码，旧版免密备份会要求为保险箱设置新的主密码。未启用主密码的旧版密钥在首次打开时会引导设置主密码完成迁移。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">隔离范围：</span>保险箱不进入全局搜索、RAG、AI 报告、普通备份与 MCP；非登录场景的密码输入框相互隔离，避免浏览器密码管理器误填。</p>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'backup'">
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">备份内容：</span>ZIP 包含待办、项目（环境 URL、变量、默认鉴权与自动登录配置）、快捷命令、文档、图、学习笔记与学习图（含文件夹树）、Skill 包、项目 AGENTS.md、项目 Wiki、Git 历史、文档模板与设置、文档引用的图片附件；单包最大 512MB。内置 Skill、保险箱和客户端 Token 缓存不包含在普通备份里；API 发送历史不导出；关联的本地文件夹默认不导出。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">关联本地文件夹：</span>导出 ZIP 时可勾选「同时导出关联的本地文件夹」，额外打包项目里配置的本地文件夹和笔记页关联的本地文件夹，只包含 Markdown、Excalidraw 及 Markdown 引用的图片；导入备份后还原为笔记页云端文件夹，不写入本机磁盘。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">手动与快照：</span>「导出 ZIP」下载完整备份，「导入 ZIP」支持合并导入或覆盖导入；「新建备份」会在服务器保存一份快照，可恢复、下载或删除。恢复前默认会先生成一份「恢复前」备份。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">覆盖 vs 合并：</span>覆盖恢复会先删除当前账号的业务数据再导入（发送历史也会清空）；合并保留现有数据再导入，可能产生重复项。自动备份可设置每天时间与保留份数（按服务器时区，当天到点后可补跑），只自动清理超出份数的旧自动备份，手动 / 恢复前备份不自动删除。</p>
              </div>
            </div>
          </template>

          <template v-else-if="item.id === 'account'">
            <div class="ws-guide-list">
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">账号：</span>在「设置 → 账号」可修改显示名称、头像（选择预设头像或上传 PNG / JPG / GIF / WebP，不超过 5MB）和密码；密码至少 10 位且包含字母与数字，修改后其他设备上的会话失效。管理员账号可从账号区打开管理后台。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">个人访问令牌：</span>在账号区生成 <code class="ws-guide-code">pat_...</code> 令牌，只显示一次；用于 MCP 或脚本调用 API，请求头带 <code class="ws-guide-code">Authorization: Bearer &lt;令牌&gt;</code>。不需要时立即吊销。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">MCP 接入：</span>在 <code class="ws-guide-code">mcp</code> 目录构建 <code class="ws-guide-code">dist/index.js</code> 后，在支持 stdio 的 AI 客户端配置命令 <code class="ws-guide-code">node &lt;仓库路径&gt;/mcp/dist/index.js</code>，环境变量 <code class="ws-guide-code">WORKSPACE_BASE_URL</code> 指向工作台地址、<code class="ws-guide-code">WORKSPACE_TOKEN_FILE</code> 指向保存令牌的文件（或 <code class="ws-guide-code">WORKSPACE_TOKEN</code>）。当前版本未内置远程 MCP 入口。</p>
              </div>
              <div class="ws-guide-row">
                <span class="ws-guide-dot"></span>
                <p><span class="ws-guide-strong">MCP 能力：</span>可读写待办、项目、文档、图、快捷命令、Skill、项目 Wiki、API 请求与发送历史，并支持全局搜索；API 请求发送会自动解析环境变量、跟随环境鉴权 / 自动登录并处理 401 重试。除删除 Wiki 页面外没有其他删除类工具，其余删除需回工作台页面操作；令牌权限等同账号本身，注意保管。</p>
              </div>
            </div>
          </template>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ws-guide {
  --g-text: #18181b;
  --g-muted: #52525b;
  --g-faint: #a1a1aa;
  --g-bg: #ffffff;
  --g-line: rgba(0, 0, 0, 0.08);
  --g-line-strong: rgba(0, 0, 0, 0.16);
  --g-soft: rgba(0, 0, 0, 0.035);
  --g-code: rgba(0, 0, 0, 0.055);
  --g-warn-bg: rgba(217, 119, 6, 0.09);
  --g-warn: #92400e;
  --g-accent-bg: rgba(37, 99, 235, 0.08);
  --g-accent: #1d4ed8;
  --g-kbd-bg: #ffffff;
  --g-kbd-shadow: rgba(0, 0, 0, 0.14);
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
  color: var(--g-text);
  font-size: 12px;
  line-height: 1.7;
}

:global(#workspace-app[data-ws-theme="dark"]) .ws-guide {
  --g-text: #ededed;
  --g-muted: #a1a1a1;
  --g-faint: #71717a;
  --g-bg: #111111;
  --g-line: rgba(255, 255, 255, 0.1);
  --g-line-strong: rgba(255, 255, 255, 0.2);
  --g-soft: rgba(255, 255, 255, 0.05);
  --g-code: rgba(255, 255, 255, 0.08);
  --g-warn-bg: rgba(251, 191, 36, 0.1);
  --g-warn: #fcd34d;
  --g-accent-bg: rgba(96, 165, 250, 0.14);
  --g-accent: #93c5fd;
  --g-kbd-bg: #1c1c1f;
  --g-kbd-shadow: rgba(0, 0, 0, 0.5);
}

.ws-guide-hero {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  border: 1px solid var(--g-line);
  border-radius: 16px;
  background: var(--g-soft);
  padding: 16px 18px;
}

.ws-guide-hero-main {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}

.ws-guide-hero-icon {
  display: grid;
  width: 38px;
  height: 38px;
  flex-shrink: 0;
  place-items: center;
  border: 1px solid var(--g-line);
  border-radius: 11px;
  background: var(--g-bg);
  color: var(--g-text);
}

.ws-guide-hero-icon svg {
  width: 20px;
  height: 20px;
}

.ws-guide-title {
  margin: 0;
  font-size: 17px;
  font-weight: 600;
  letter-spacing: -0.01em;
}

.ws-guide-sub {
  margin: 3px 0 0;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.65;
}

.ws-guide-count {
  flex-shrink: 0;
  border: 1px solid var(--g-line);
  border-radius: 999px;
  background: var(--g-bg);
  padding: 2px 8px;
  color: var(--g-muted);
  font-size: 11px;
  white-space: nowrap;
}

.ws-guide-body {
  display: grid;
  grid-template-columns: 208px minmax(0, 1fr);
  gap: 20px;
  align-items: start;
}

.ws-guide-side {
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: flex-start;
  padding: 2px 0 8px;
}

.ws-guide-toc {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 1px;
  width: 100%;
  border-left: 1px solid var(--g-line);
}

.ws-guide-toc-label {
  padding: 0 0 6px 12px;
  color: var(--g-faint);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.1em;
}

.ws-guide-toc button {
  display: flex;
  align-items: center;
  gap: 7px;
  width: 100%;
  margin-left: -1px;
  border: 0;
  border-left: 2px solid transparent;
  border-radius: 0 8px 8px 0;
  background: transparent;
  padding: 6px 8px 6px 10px;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.4;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.15s, color 0.15s, border-color 0.15s;
}

.ws-guide-toc button:hover {
  background: var(--g-soft);
  color: var(--g-text);
}

.ws-guide-toc button.active {
  border-left-color: var(--g-text);
  background: var(--g-soft);
  color: var(--g-text);
  font-weight: 600;
}

.ws-guide-toc-num {
  flex-shrink: 0;
  width: 17px;
  color: var(--g-faint);
  font-size: 10px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.ws-guide-toc button.active .ws-guide-toc-num {
  color: var(--g-muted);
}

.ws-guide-toc-title {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ws-guide-topbtn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-left: 12px;
  border: 1px solid var(--g-line);
  border-radius: 8px;
  background: var(--g-bg);
  padding: 5px 8px;
  color: var(--g-muted);
  font-size: 11px;
  cursor: pointer;
  transition: background-color 0.15s, color 0.15s;
}

.ws-guide-topbtn:hover {
  background: var(--g-soft);
  color: var(--g-text);
}

.ws-guide-topbtn svg {
  width: 12px;
  height: 12px;
}

.ws-guide-main {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.ws-guide-section {
  scroll-margin-top: 8px;
  border: 1px solid var(--g-line);
  border-radius: 14px;
  background: var(--g-bg);
  padding: 16px 18px 17px;
}

.ws-guide-section-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--g-line);
}

.ws-guide-badge {
  display: grid;
  width: 27px;
  height: 27px;
  flex-shrink: 0;
  place-items: center;
  border: 1px solid var(--g-line);
  border-radius: 8px;
  background: var(--g-soft);
  color: var(--g-muted);
  font-size: 10.5px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.02em;
}

.ws-guide-section h4 {
  margin: 0;
  font-size: 14.5px;
  font-weight: 600;
  letter-spacing: -0.01em;
  line-height: 1.4;
}

.ws-guide-section-summary {
  margin: 2px 0 0;
  color: var(--g-faint);
  font-size: 11px;
  line-height: 1.5;
}

.ws-guide-p {
  margin: 0;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.7;
}

.ws-guide-label {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 16px;
  color: var(--g-text);
  font-size: 12px;
  font-weight: 600;
}

.ws-guide-label::before {
  content: '';
  width: 3px;
  height: 11px;
  flex-shrink: 0;
  border-radius: 999px;
  background: var(--g-faint);
}

.ws-guide-section-head + .ws-guide-label {
  margin-top: 0;
}

.ws-guide-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: 8px;
}

.ws-guide-label + .ws-guide-list {
  margin-top: 6px;
}

.ws-guide-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.7;
}

.ws-guide-dot {
  margin-top: 8px;
  width: 4px;
  height: 4px;
  flex-shrink: 0;
  border-radius: 999px;
  background: var(--g-faint);
}

.ws-guide-steps {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}

.ws-guide-step {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.7;
}

.ws-guide-num {
  display: grid;
  width: 20px;
  height: 20px;
  flex-shrink: 0;
  place-items: center;
  border: 1px solid var(--g-line);
  border-radius: 999px;
  background: var(--g-soft);
  color: var(--g-text);
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1;
}

.ws-guide-kv-list {
  margin-top: 8px;
  border: 1px solid var(--g-line);
  border-radius: 12px;
  overflow: hidden;
}

.ws-guide-kv {
  display: grid;
  grid-template-columns: minmax(98px, 150px) minmax(0, 1fr);
  gap: 12px;
  align-items: start;
  border-bottom: 1px solid var(--g-line);
  padding: 9px 12px;
  color: var(--g-muted);
  font-size: 12px;
  line-height: 1.7;
}

.ws-guide-kv:last-child {
  border-bottom: 0;
}

.ws-guide-k {
  color: var(--g-text);
  font-weight: 600;
}

.ws-guide-strong {
  color: var(--g-text);
  font-weight: 600;
}

.ws-guide-2col {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin-top: 10px;
}

.ws-guide-card {
  border: 1px solid var(--g-line);
  border-radius: 12px;
  background: var(--g-soft);
  padding: 10px 12px;
}

.ws-guide-card-title {
  color: var(--g-text);
  font-size: 11px;
  font-weight: 600;
}

.ws-guide-note {
  margin-top: 10px;
  border-radius: 10px;
  background: var(--g-warn-bg);
  padding: 9px 12px;
  color: var(--g-warn);
  font-size: 11.5px;
  line-height: 1.7;
}

.ws-guide-note-title {
  font-weight: 600;
}

.ws-guide-tip {
  background: var(--g-accent-bg);
  color: var(--g-accent);
}

.ws-guide-code {
  border-radius: 5px;
  background: var(--g-code);
  padding: 1px 5px;
  color: var(--g-text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  font-size: 11px;
  word-break: break-word;
}

.ws-guide-key {
  display: inline-flex;
  align-items: center;
  border: 1px solid var(--g-line-strong);
  border-radius: 5px;
  background: var(--g-kbd-bg);
  box-shadow: 0 1px 0 var(--g-kbd-shadow);
  padding: 0 5px;
  color: var(--g-text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  font-size: 10.5px;
  line-height: 1.6;
  white-space: nowrap;
}

.ws-guide-pre {
  margin: 6px 0 0;
  border: 1px solid var(--g-line);
  border-radius: 10px;
  background: var(--g-soft);
  padding: 9px 11px;
  overflow-x: auto;
  color: var(--g-text);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  font-size: 11px;
  line-height: 1.65;
  white-space: pre-wrap;
}

.ws-guide-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  border: 1px dashed var(--g-line-strong);
  border-radius: 14px;
  padding: 36px 16px;
  text-align: center;
}

.ws-guide-empty-title {
  margin: 0;
  color: var(--g-text);
  font-size: 13px;
  font-weight: 600;
}

.ws-guide-empty-sub {
  margin: 0;
  color: var(--g-muted);
  font-size: 12px;
}

.ws-guide-empty button {
  margin-top: 6px;
  border-radius: 8px;
  background: var(--g-soft);
  padding: 6px 12px;
  color: var(--g-text);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.15s;
}

.ws-guide-empty button:hover {
  background: var(--g-code);
}

@media (max-width: 1024px) {
  .ws-guide-body {
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
  }

  .ws-guide-side {
    z-index: 5;
    flex-direction: row;
    align-items: center;
    width: 100%;
    margin: 0 -2px;
    padding: 8px 2px;
    border-bottom: 1px solid var(--g-line);
    background: var(--g-bg);
  }

  .ws-guide-toc {
    flex: 1;
    flex-direction: row;
    gap: 4px;
    width: auto;
    min-width: 0;
    border-left: 0;
    overflow-x: auto;
    scrollbar-width: none;
  }

  .ws-guide-toc::-webkit-scrollbar {
    display: none;
  }

  .ws-guide-toc-label,
  .ws-guide-toc-num,
  .ws-guide-topbtn {
    display: none;
  }

  .ws-guide-toc button {
    width: auto;
    flex-shrink: 0;
    margin-left: 0;
    border-left: 0;
    border-radius: 999px;
    padding: 5px 10px;
    white-space: nowrap;
  }

  .ws-guide-toc button.active {
    background: var(--g-code);
  }

  .ws-guide-section {
    scroll-margin-top: 48px;
  }
}

@media (max-width: 640px) {
  .ws-guide-hero {
    padding: 14px;
  }

  .ws-guide-hero-icon {
    display: none;
  }

  .ws-guide-section {
    padding: 14px;
  }

  .ws-guide-kv {
    grid-template-columns: minmax(0, 1fr);
    gap: 2px;
  }

  .ws-guide-2col {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
