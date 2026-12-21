<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ApiError } from '../../shared/api'
import { cancelProjectWikiJob, deleteProjectWiki, generateProjectWiki, getLatestWikiJob, getProjectWikiStatus, listProjectWiki, projectWikiRawUrl, retryFailedProjectWikiJob } from './api'
import type { Project } from '../projects/types'
import type { WikiGenerateMode, WikiJob, WikiPageKind, WikiPageSummary, WikiStatus } from './types'
import { messageOf } from '../../shared/utils'
import { useToast } from '../../shared/lib/toast'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import SearchSelect from '../../shared/components/ui/SearchSelect.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import Toast from '../../shared/components/Toast.vue'

const props = defineProps<{ project: Project; standalone?: boolean }>()
const emit = defineEmits<{ close: []; unauthorized: [] }>()

const { toast, show } = useToast()
const pages = ref<WikiPageSummary[]>([])
const loading = ref(true)
const error = ref('')
const keyword = ref('')
const activeKey = ref('')
const activeSlug = ref('')
const presenting = ref(false)
const frameEl = ref<HTMLIFrameElement | null>(null)
const pendingDelete = ref<WikiPageSummary | null>(null)
const reloadKey = ref(0)
const job = ref<WikiJob | null>(null)
const starting = ref(false)
const cancelling = ref(false)
const retrying = ref(false)
const status = ref<WikiStatus | null>(null)
const generatingMode = ref<WikiGenerateMode>('full')

const repos = computed(() =>
  (props.project.repos ?? []).filter((repo) => (repo.localPath ?? '').trim()))
const repoId = ref(repos.value[0]?.id ?? '')
const repoOptions = computed(() =>
  repos.value.map((repo) => ({ value: repo.id, label: repo.name || repo.localPath || repo.id })))
const canGenerate = computed(() => repos.value.length > 0)
const running = computed(() => job.value?.status === 'running' || job.value?.status === 'queued')
const progressPercent = computed(() => {
  const value = job.value
  if (!value || !value.total) return 0
  return Math.min(100, Math.round((value.done / value.total) * 100))
})
const hasPages = computed(() => pages.value.length > 0)
const upToDate = computed(() => hasPages.value && status.value?.reason === 'up_to_date')
const primaryLabel = computed(() => {
  if (running.value) return generatingMode.value === 'incremental' ? '更新中…' : '生成中…'
  return hasPages.value ? '更新' : '生成'
})
const primaryDisabled = computed(() =>
  !canGenerate.value || running.value || starting.value || retrying.value || (hasPages.value && upToDate.value))
const primaryTitle = computed(() => {
  if (!canGenerate.value) return '先在项目里填写本地文件夹'
  if (hasPages.value && upToDate.value) return '代码没有新提交，Wiki 已是最新'
  if (hasPages.value) return '按代码变更增量更新受影响的页面'
  return '读取本地仓库生成 Wiki'
})
const changedFilesTitle = computed(() =>
  status.value?.changedFiles?.length ? status.value.changedFiles.join('\n') : '')
const statusReasonText = computed(() => {
  const value = status.value
  if (!value) return ''
  if (!hasPages.value || value.reason === 'no_pages') return '还没有 Wiki 页面'
  if (value.reason === 'up_to_date') {
    return `已是最新${value.currentRevision ? ` · ${value.currentRevision.slice(0, 7)}` : ''}`
  }
  if (value.reason === 'stale') {
    return `代码有更新${value.changedCount ? ` · ${value.changedCount} 个文件` : ''}`
  }
  if (value.reason === 'not_git') return '本地文件夹不是 Git 仓库，更新将全量生成'
  if (value.reason === 'no_baseline') return 'Wiki 还没有绑定当前代码版本，更新将全量生成'
  return '无法对比代码变更，更新将全量生成'
})
const statusReasonClass = computed(() => {
  const value = status.value
  if (!value) return ''
  if (value.reason === 'up_to_date' || value.reason === 'no_pages') {
    return 'text-[#52525b] dark:text-[#a1a1a1]'
  }
  if (value.reason === 'stale') return 'font-medium text-[#b45309] dark:text-[#fbbf24]'
  return 'text-[#52525b] dark:text-[#a1a1a1]'
})

const failedPages = computed(() =>
  (job.value?.pages ?? []).filter((page) => page.status === 'failed'))
const showJobPanel = computed(() => {
  const value = job.value
  if (!value) return false
  if (running.value) return true
  return value.status === 'failed'
    || value.status === 'cancelled'
    || failedPages.value.length > 0
    || Boolean(value.error)
})

interface WikiSection {
  label: string
  page: WikiPageSummary
}

interface WikiEntry {
  key: string
  title: string
  kind: WikiPageKind
  index: number
  sections: WikiSection[]
}

function pageIndex(page: WikiPageSummary): number {
  return Number(page.slug.match(/(\d+)$/)?.[1] ?? 0)
}

function sectionLabel(page: WikiPageSummary): string {
  if (page.slug.startsWith('doc-')) return '说明'
  if (page.kind === 'flow') return '业务流程'
  if (page.kind === 'state') return '状态流转'
  if (page.kind === 'overview') return '架构图'
  return '图'
}

const entries = computed<WikiEntry[]>(() => {
  const list = pages.value
  const result: WikiEntry[] = []

  // 总览：说明 + 架构图放一起
  const overviewDoc = list.find((page) => page.slug === 'doc-overview')
  const overviewDiagram = list.find((page) => page.slug === 'overview')
  if (overviewDoc || overviewDiagram) {
    result.push({
      key: 'overview',
      title: '总览',
      kind: 'overview',
      index: 0,
      sections: [overviewDoc, overviewDiagram]
        .filter((page): page is WikiPageSummary => Boolean(page))
        .map((page) => ({ label: sectionLabel(page), page }))
    })
  }

  // 业务域：说明 + 归属该域的流程/状态图
  const domainEntries = new Map<string, WikiEntry>()
  for (const page of list.filter((item) =>
    item.kind === 'domain' && item.slug.startsWith('doc-domain-'))) {
    const name = (page.module || page.title).trim()
    const entry: WikiEntry = {
      key: `domain:${name}`,
      title: name,
      kind: 'domain',
      index: pageIndex(page),
      sections: [{ label: '说明', page }]
    }
    domainEntries.set(name, entry)
    result.push(entry)
  }

  const leftovers: WikiEntry[] = []
  for (const page of list) {
    if (page.kind !== 'flow' && page.kind !== 'state') continue
    const label = sectionLabel(page)
    const owner = page.module ? domainEntries.get(page.module.trim()) : undefined
    if (owner) {
      owner.sections.push({ label, page })
    } else {
      leftovers.push({
        key: page.slug,
        title: page.title,
        kind: page.kind,
        index: pageIndex(page),
        sections: [{ label, page }]
      })
    }
  }
  leftovers.sort((left, right) =>
    (left.kind === right.kind ? left.index - right.index : left.kind === 'flow' ? -1 : 1)
    || left.title.localeCompare(right.title))
  result.push(...leftovers)

  // 其他文档页（如通知与定时任务）
  for (const page of list) {
    if (page.kind !== 'domain' || page.slug.startsWith('doc-domain-')) continue
    result.push({
      key: page.slug,
      title: page.title,
      kind: page.kind,
      index: 999,
      sections: [{ label: '说明', page }]
    })
  }
  return result
})

const filteredEntries = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  if (!term) return entries.value
  return entries.value.filter((entry) => {
    if (entry.title.toLowerCase().includes(term) || entry.key.toLowerCase().includes(term)) {
      return true
    }
    return entry.sections.some((section) =>
      section.label.toLowerCase().includes(term)
      || section.page.title.toLowerCase().includes(term))
  })
})

const activeEntry = computed(() =>
  entries.value.find((entry) => entry.key === activeKey.value) ?? entries.value[0] ?? null)

const activeSection = computed<WikiSection | null>(() => {
  const entry = activeEntry.value
  if (!entry) return null
  return entry.sections.find((section) => section.page.slug === activeSlug.value)
    ?? entry.sections[0]
    ?? null
})

const initialSlug = new URLSearchParams(window.location.search).get('slug') ?? ''

function selectEntry(entry: WikiEntry): void {
  activeKey.value = entry.key
  activeSlug.value = entry.sections[0]?.page.slug ?? ''
  presenting.value = false
}

function syncWikiUrl(slug: string): void {
  const url = new URL(window.location.href)
  url.searchParams.set('wiki', props.project.name)
  url.searchParams.set('slug', slug)
  history.replaceState(history.state, '', url)
}

function onWikiMessage(event: MessageEvent): void {
  const data = event.data as { type?: string; active?: boolean } | null
  if (!data || data.type !== 'wiki-present') return
  presenting.value = Boolean(data.active)
}

function onPresentKeydown(event: KeyboardEvent): void {
  if (!presenting.value || event.key !== 'Escape') return
  frameEl.value?.contentWindow?.postMessage({ type: 'wiki-exit-present' }, '*')
  presenting.value = false
}

watch(activeSection, (section) => {
  if (section) syncWikiUrl(section.page.slug)
})

function iframeSrcOf(page: WikiPageSummary): string {
  return `${projectWikiRawUrl(props.project.name, page.slug)}?v=${encodeURIComponent(page.updatedAt)}`
}

function chipText(section: WikiSection): string {
  if (section.page.slug.startsWith('doc-')) return '说明'
  const short = section.page.title.replace(/^(流程|状态)：/, '')
  return `${section.label} · ${short}`
}

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  error.value = messageOf(err)
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const list = await listProjectWiki(props.project.name)
    pages.value = list
    if (!entries.value.some((entry) => entry.key === activeKey.value)) {
      const target = initialSlug
        ? entries.value.find((entry) =>
          entry.sections.some((section) => section.page.slug === initialSlug))
        : undefined
      if (target) {
        activeKey.value = target.key
        activeSlug.value = initialSlug
      } else {
        activeKey.value = entries.value[0]?.key ?? ''
        activeSlug.value = entries.value[0]?.sections[0]?.page.slug ?? ''
      }
    } else if (!activeEntry.value?.sections.some((section) =>
      section.page.slug === activeSlug.value)) {
      activeSlug.value = activeEntry.value?.sections[0]?.page.slug ?? ''
    }
  } catch (err) {
    handleError(err)
  } finally {
    loading.value = false
  }
  await refreshStatus()
}

async function refreshStatus(): Promise<void> {
  try {
    status.value = await getProjectWikiStatus(props.project.name, repoId.value || null)
  } catch (err) {
    status.value = null
    if (err instanceof ApiError && err.status === 401) emit('unauthorized')
  }
}

watch(repoId, () => {
  void refreshStatus()
})

async function removeConfirmed(): Promise<void> {
  const target = pendingDelete.value
  if (!target) return
  try {
    await deleteProjectWiki(props.project.name, target.slug)
    pendingDelete.value = null
    show('已删除')
    await load()
  } catch (err) {
    handleError(err)
  }
}

function openPageInNewTab(page: WikiPageSummary): void {
  const url = new URL('/workspace', window.location.origin)
  url.searchParams.set('wiki', props.project.name)
  url.searchParams.set('slug', page.slug)
  url.searchParams.set('standalone', '1')
  window.open(url.toString(), '_blank', 'noopener')
}

function reloadFrames(): void {
  reloadKey.value += 1
}

let pollTimer: number | undefined

function stopPoll(): void {
  if (pollTimer !== undefined) {
    window.clearTimeout(pollTimer)
    pollTimer = undefined
  }
}

function poll(): void {
  stopPoll()
  if (!running.value) return
  pollTimer = window.setTimeout(async () => {
    try {
      const latest = await getLatestWikiJob(props.project.name)
      if (latest) job.value = latest
      if (running.value) {
        poll()
        return
      }
      await load()
      const jobPages = job.value?.pages ?? []
      if (jobPages.some((page) => page.status === 'done')) {
        show('Wiki 已更新')
      } else if (job.value?.status === 'done' && jobPages.length === 0) {
        show('Wiki 已是最新')
      }
    } catch (err) {
      handleError(err)
    }
  }, 2500)
}

async function startGenerate(mode: WikiGenerateMode = 'full'): Promise<void> {
  if (starting.value || running.value) return
  starting.value = true
  generatingMode.value = mode
  error.value = ''
  try {
    job.value = await generateProjectWiki(props.project.name, repoId.value || null, mode)
    poll()
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
    } else {
      show(messageOf(err))
    }
  } finally {
    starting.value = false
  }
}

function startUpdate(): void {
  if (starting.value || running.value) return
  if (!hasPages.value) {
    void startGenerate('full')
    return
  }
  if (upToDate.value) {
    show('Wiki 已是最新，无需更新')
    return
  }
  void startGenerate('incremental')
}

function startFull(): void {
  void startGenerate('full')
}

async function interruptJob(): Promise<void> {
  const current = job.value
  if (!current || !running.value || cancelling.value) return
  cancelling.value = true
  try {
    job.value = await cancelProjectWikiJob(props.project.name, current.id)
    show('已中断生成')
  } catch (err) {
    handleError(err)
  } finally {
    cancelling.value = false
  }
}

async function retryFailedPages(): Promise<void> {
  const current = job.value
  if (!current || running.value || starting.value || retrying.value) return
  retrying.value = true
  error.value = ''
  try {
    job.value = await retryFailedProjectWikiJob(props.project.name, current.id)
    poll()
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
    } else {
      show(messageOf(err))
    }
  } finally {
    retrying.value = false
  }
}

async function resumeJob(): Promise<void> {
  try {
    const latest = await getLatestWikiJob(props.project.name)
    if (!latest) return
    job.value = latest
    if (latest.status === 'running' || latest.status === 'queued') poll()
  } catch {
    // 状态接口不可用时不阻塞页面
  }
}

onMounted(async () => {
  window.addEventListener('message', onWikiMessage)
  window.addEventListener('keydown', onPresentKeydown)
  await load()
  await resumeJob()
})

onUnmounted(() => {
  window.removeEventListener('message', onWikiMessage)
  window.removeEventListener('keydown', onPresentKeydown)
  stopPoll()
})
</script>

<template>
  <div
    :class="standalone
      ? (presenting
        ? 'fixed inset-0 z-[1000] bg-white dark:bg-[#0b0b0b]'
        : 'flex h-full w-full flex-col overflow-hidden bg-white dark:bg-[#111111]')
      : (presenting
        ? 'fixed inset-0 z-[1000] bg-white dark:bg-[#0b0b0b]'
        : 'fixed inset-0 z-[1000] flex items-center justify-center bg-black/40 p-[2px] dark:bg-black/60')"
    @mousedown.self="!standalone && emit('close')"
  >
    <div
      :class="standalone
        ? 'flex h-full min-h-0 w-full flex-col overflow-hidden bg-white dark:bg-[#111111]'
        : (presenting
          ? 'flex h-full w-full flex-col overflow-hidden bg-white dark:bg-[#0b0b0b]'
          : 'flex h-[min(92vh,900px)] w-full max-w-[1480px] flex-col overflow-hidden rounded-xl border border-black/[0.10] bg-white shadow-[0_24px_80px_rgba(0,0,0,0.22)] dark:border-white/10 dark:bg-[#111111]')"
      :role="standalone ? undefined : 'dialog'"
      :aria-modal="standalone ? undefined : 'true'"
      aria-label="项目 Wiki"
    >
      <header v-if="!presenting" class="flex items-center gap-2 border-b border-black/[0.06] px-4 py-3 dark:border-white/[0.08]">
        <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-black/[0.05] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">
          <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <rect x="2.5" y="2.5" width="4.5" height="4" rx="1" stroke="currentColor" stroke-width="1.3" />
            <rect x="9" y="2.5" width="4.5" height="4" rx="1" stroke="currentColor" stroke-width="1.3" />
            <rect x="2.5" y="9.5" width="4.5" height="4" rx="1" stroke="currentColor" stroke-width="1.3" />
            <rect x="9" y="9.5" width="4.5" height="4" rx="1" stroke="currentColor" stroke-width="1.3" />
            <path d="M7 4.5h2M4.75 6.5v3M11.25 6.5v3" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" />
          </svg>
        </span>
        <div class="min-w-0">
          <h2 class="text-[15px] font-semibold tracking-[-0.01em]">项目 Wiki</h2>
          <p class="flex min-w-0 items-center gap-1 text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
            <span class="truncate">{{ project.title }} · {{ entries.length }} 个主题</span>
            <template v-if="status">
              <span class="shrink-0 opacity-50">·</span>
              <span class="shrink-0" :class="statusReasonClass" :title="changedFilesTitle">{{ statusReasonText }}</span>
              <span
                v-if="status.dirty"
                class="truncate text-[#b45309] dark:text-[#fbbf24]"
                title="工作区有未提交改动，更新只包含已提交代码"
              >· 有未提交改动</span>
            </template>
          </p>
        </div>
        <div class="ml-auto flex shrink-0 items-center gap-1">
          <Button
            v-if="running"
            size="sm"
            variant="ghost"
            :disabled="cancelling"
            title="中断当前生成任务"
            @click="interruptJob"
          >{{ cancelling ? '中断中…' : '中断' }}</Button>
          <Button
            v-if="hasPages"
            size="sm"
            variant="ghost"
            :disabled="!canGenerate || running || starting"
            title="忽略变更检测，重新生成全部页面"
            @click="startFull"
          >全量生成</Button>
          <Button
            size="sm"
            variant="primary"
            :disabled="primaryDisabled"
            :title="primaryTitle"
            @click="startUpdate"
          >{{ primaryLabel }}</Button>
          <Button size="sm" variant="ghost" :disabled="!activeEntry" @click="reloadFrames">刷新</Button>
          <Button v-if="!standalone" size="icon" variant="ghost" aria-label="关闭" @click="emit('close')">
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
          </Button>
        </div>
      </header>

      <div
        v-if="job && !presenting && showJobPanel"
        class="border-b border-black/[0.06] px-4 py-1.5 dark:border-white/[0.08]"
      >
        <div class="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[11px]">
          <span class="font-medium">{{ job.stage }}</span>
          <span class="tabular-nums text-[#52525b] dark:text-[#a1a1a1]">
            {{ job.done }}/{{ job.total || '—' }}
          </span>
          <span v-if="job.error" class="text-[#dc2626]">{{ job.error }}</span>
          <button
            v-if="!running"
            type="button"
            class="ml-auto text-[#52525b] hover:underline dark:text-[#a1a1a1]"
            @click="job = null"
          >收起</button>
        </div>
        <div v-if="running" class="mt-1 h-0.5 overflow-hidden rounded-full bg-black/[0.06] dark:bg-white/[0.10]">
          <div
            class="h-full rounded-full bg-[#18181b] transition-[width] duration-500 dark:bg-[#ededed]"
            :style="{ width: `${Math.max(4, progressPercent)}%` }"
          ></div>
        </div>
        <div v-if="failedPages.length" class="mt-1 flex items-start gap-2">
          <ul class="min-w-0 flex-1 space-y-0.5">
            <li
              v-for="page in failedPages"
              :key="page.slug"
              class="truncate text-[11px] text-[#dc2626]/85"
              :title="page.error"
            >{{ page.title }}：{{ page.error }}</li>
          </ul>
          <Button
            v-if="!running"
            size="sm"
            variant="secondary"
            :disabled="cancelling || starting || retrying"
            title="只重新生成失败的页面，不重跑已成功的页面"
            @click="retryFailedPages"
          >{{ retrying ? '重试中…' : '重试失败页' }}</Button>
        </div>
      </div>

      <div class="flex min-h-0 flex-1">
        <aside
          v-if="!presenting"
          class="flex w-[280px] shrink-0 flex-col border-r border-black/[0.06] dark:border-white/[0.08]"
        >
          <div v-if="repos.length > 1" class="px-2.5 pt-2.5">
            <SearchSelect v-model="repoId" :options="repoOptions" aria-label="选择仓库" />
          </div>
          <div class="p-2.5">
            <Input v-model="keyword" placeholder="搜索主题" />
          </div>
          <div class="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
            <div v-if="loading" class="space-y-2 px-1 py-2">
              <div v-for="index in 4" :key="index" class="h-9 animate-pulse rounded-lg bg-black/[0.05] dark:bg-white/[0.06]"></div>
            </div>
            <p v-else-if="error" class="px-2 py-3 text-[12px] text-[#dc2626]">{{ error }}</p>
            <p v-else-if="!entries.length" class="px-2 py-3 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
              还没有内容。点右上角「生成」，会出系统概览、业务域说明、业务流程和状态流转。
            </p>
            <p v-else-if="!filteredEntries.length" class="px-2 py-3 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
              没有匹配的主题。
            </p>
            <button
              v-for="entry in filteredEntries"
              :key="entry.key"
              type="button"
              class="mb-0.5 flex w-full flex-col gap-0.5 rounded-lg px-2.5 py-2 text-left transition-colors"
              :class="entry.key === activeEntry?.key
                ? 'bg-black/[0.07] dark:bg-white/[0.10]'
                : 'hover:bg-black/[0.04] dark:hover:bg-white/[0.06]'"
              @click="selectEntry(entry)"
            >
              <span class="truncate text-[12.5px] font-medium">{{ entry.title }}</span>
              <span class="truncate text-[10.5px] text-[#52525b] dark:text-[#a1a1a1]">
                {{ entry.sections.map((section) => section.label).join(' + ') }}
              </span>
            </button>
          </div>
        </aside>

        <main class="flex min-w-0 flex-1 flex-col bg-black/[0.02] dark:bg-black/20">
          <template v-if="activeEntry && activeSection">
            <div
              v-if="!presenting"
              class="flex shrink-0 flex-wrap items-center gap-1.5 border-b border-black/[0.06] bg-white/95 px-4 py-2 backdrop-blur dark:border-white/[0.08] dark:bg-[#111111]/95"
            >
              <span class="mr-1 text-[12.5px] font-semibold">{{ activeEntry.title }}</span>
              <button
                v-for="section in activeEntry.sections"
                :key="`tab-${section.page.slug}`"
                type="button"
                class="max-w-[260px] truncate rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors"
                :class="section.page.slug === activeSection.page.slug
                  ? 'border-transparent bg-[#18181b] text-white dark:bg-[#ededed] dark:text-[#0a0a0a]'
                  : 'border-black/[0.08] bg-black/[0.03] text-[#52525b] hover:bg-black/[0.07] hover:text-[#18181b] dark:border-white/[0.12] dark:bg-white/[0.06] dark:text-[#a1a1a1] dark:hover:bg-white/[0.10] dark:hover:text-[#ededed]'"
                :title="section.page.title"
                @click="activeSlug = section.page.slug"
              >{{ chipText(section) }}</button>
              <div class="ml-auto flex shrink-0 items-center gap-1">
                <button
                  type="button"
                  class="rounded px-1.5 py-0.5 text-[11px] text-[#52525b] hover:bg-black/[0.05] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                  title="在新标签页单独打开当前页面，不显示工作台弹窗"
                  @click="openPageInNewTab(activeSection.page)"
                >新窗口</button>
                <button
                  type="button"
                  class="rounded px-1.5 py-0.5 text-[11px] text-[#dc2626]/80 hover:bg-[#dc2626]/10 hover:text-[#dc2626]"
                  @click="pendingDelete = activeSection.page"
                >删除</button>
              </div>
            </div>
            <iframe
              ref="frameEl"
              :key="`${activeSection.page.slug}-${reloadKey}`"
              :src="iframeSrcOf(activeSection.page)"
              class="min-h-0 w-full flex-1 border-0 bg-white dark:bg-[#0b0b0b]"
              sandbox="allow-scripts allow-popups allow-downloads"
              :title="activeSection.page.title"
            ></iframe>
          </template>
          <div v-else class="flex h-full flex-col items-center justify-center gap-2 px-6 text-center">
            <p class="text-[14px] font-semibold">
              {{ loading ? '加载中…' : 'Wiki 为空' }}
            </p>
            <p v-if="!loading" class="max-w-[460px] text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
              <template v-if="canGenerate">
                点右上角「生成」，工作台会读本地代码，按业务域出说明文档、业务流程图和状态流转图；生成期间可以关掉这个面板。
              </template>
              <template v-else>
                先在项目里填写「本地文件夹」（项目编辑 → 代码仓库），保存后再点「生成」。
              </template>
            </p>
            <Button
              v-if="!loading && canGenerate"
              class="mt-1"
              size="sm"
              variant="primary"
              :disabled="running || starting"
              @click="startGenerate"
            >{{ running ? '生成中…' : '开始生成' }}</Button>
          </div>
        </main>
      </div>
    </div>

    <ConfirmDialog
      v-if="pendingDelete"
      title="删除页面"
      :message="`确定删除「${pendingDelete.title}」？重新生成前不可恢复。`"
      confirm-text="删除"
      @confirm="removeConfirmed"
      @close="pendingDelete = null"
    />

    <Toast :message="toast" />
  </div>
</template>
