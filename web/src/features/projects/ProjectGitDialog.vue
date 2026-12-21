<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ApiError } from '../../shared/api'
import { lockBodyScroll, unlockBodyScroll } from '../../shared/lib/dialog'
import { deleteProjectGit, getProjectGit, getProjectGitCommit, syncProjectGit } from './api'
import type { GitBranch, GitCommit, GitHistory, Project } from './types'
import { collapseLinearChains, collapsedChainStart, filterGitCommits, refLabel } from './gitHistory'
import { copyText, formatDateTime, messageOf } from '../../shared/utils'
import { isStandalone } from '../../shared/platform'
import { useToast } from '../../shared/lib/toast'
import GitGraph from './GitGraph.vue'
import GitImportDialog from './GitImportDialog.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import Toast from '../../shared/components/Toast.vue'
import Button from '../../shared/components/ui/Button.vue'

const props = defineProps<{ project: Project }>()
const emit = defineEmits<{ close: []; unauthorized: [] }>()

const history = ref<GitHistory | null>(null)
const loading = ref(true)
const error = ref('')
const importOpen = ref(false)
const clearOpen = ref(false)
const clearing = ref(false)
const author = ref('')
const from = ref('')
const to = ref('')
const selected = ref<GitCommit | null>(null)
const detailLoading = ref(false)
const detailError = ref('')
const detailCache = new Map<string, GitCommit>()
const { toast, show } = useToast()

const standalone = isStandalone()
const activeRepo = ref('')
const syncing = ref(false)
const repos = computed(() => history.value?.repos ?? [])
const allCommits = computed(() => history.value?.commits ?? [])
const activeBranch = ref<{ repo: string; name: string; tip: string } | null>(null)
const commits = computed(() => {
  const list = activeRepo.value
    ? allCommits.value.filter((commit) => (commit.repo ?? '') === activeRepo.value)
    : allCommits.value
  const branch = activeBranch.value
  if (!branch) return list
  const reachable = reachableFrom(branch.tip, branch.repo)
  return list.filter((commit) => reachable.has(commit.hash))
})

function reachableFrom(tip: string, repo: string): Set<string> {
  const byHash = new Map(
    allCommits.value
      .filter((commit) => (commit.repo ?? '') === repo)
      .map((commit) => [commit.hash, commit])
  )
  const seen = new Set<string>()
  const stack = [tip]
  while (stack.length) {
    const hash = stack.pop() as string
    if (!hash || seen.has(hash)) continue
    seen.add(hash)
    for (const parent of byHash.get(hash)?.parents ?? []) stack.push(parent)
  }
  return seen
}

const branchGroups = computed(() => {
  const list = activeRepo.value
    ? repos.value.filter((repo) => repo.id === activeRepo.value)
    : repos.value
  const groups: {
    key: string
    label: string
    items: (GitBranch & { repo: string })[]
  }[] = []
  for (const repo of list) {
    const branches = repo.branches ?? []
    if (!branches.length) continue
    const suffix = list.length > 1 ? ` · ${repo.name}` : ''
    const sortBranches = (items: (GitBranch & { repo: string })[]) =>
      [...items].sort((a, b) =>
        Number(b.current) - Number(a.current) || a.name.localeCompare(b.name)
      )
    const local = sortBranches(branches
      .filter((branch) => !branch.remote)
      .map((branch) => ({ ...branch, repo: repo.id })))
    const remote = sortBranches(branches
      .filter((branch) => branch.remote)
      .map((branch) => ({ ...branch, repo: repo.id })))
    if (local.length) groups.push({ key: `${repo.id}:local`, label: `本地${suffix}`, items: local })
    if (remote.length) groups.push({ key: `${repo.id}:remote`, label: `远程${suffix}`, items: remote })
  }
  return groups
})
const hasBranches = computed(() => branchGroups.value.length > 0)
const activeRepoMeta = computed(() =>
  repos.value.find((repo) => repo.id === activeRepo.value) ?? null
)
const repoNames = computed(() => {
  const map: Record<string, string> = {}
  for (const repo of repos.value) map[repo.id] = repo.name
  if (repos.value.some((repo) => !repo.id)) map[''] = '未关联仓库'
  return map
})
const canSync = computed(
  () => standalone && !!activeRepoMeta.value?.localPath && !syncing.value
)
const filtered = computed(() => filterGitCommits(commits.value, {
  author: author.value,
  from: from.value,
  to: to.value
}))

// 类似 PyCharm 的 Collapse Linear Branches：默认折叠长线性历史，点占位行展开
const collapseLinear = ref(true)
const expandedChains = ref<Set<string>>(new Set())
const visibleCommits = computed(() => collapseLinearChains(
  filtered.value,
  expandedChains.value,
  collapseLinear.value
))

const branchQuery = ref('')
const collapsedGroups = ref<Set<string>>(new Set())
const visibleBranchGroups = computed(() => {
  const query = branchQuery.value.trim().toLowerCase()
  if (!query) return branchGroups.value
  return branchGroups.value
    .map((group) => ({
      ...group,
      items: group.items.filter((branch) => branch.name.toLowerCase().includes(query))
    }))
    .filter((group) => group.items.length > 0)
})

function isGroupCollapsed(key: string): boolean {
  return collapsedGroups.value.has(key)
}

function toggleGroup(key: string): void {
  const next = new Set(collapsedGroups.value)
  if (next.has(key)) {
    next.delete(key)
  } else {
    next.add(key)
  }
  collapsedGroups.value = next
}

function collapseAllGroups(): void {
  collapsedGroups.value = new Set(branchGroups.value.map((group) => group.key))
}

function expandAllGroups(): void {
  collapsedGroups.value = new Set()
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
    history.value = await getProjectGit(props.project.name)
  } catch (err) {
    handleError(err)
  } finally {
    loading.value = false
  }
}

const fullMessage = computed(() => {
  if (!selected.value) return ''
  return [selected.value.subject, selected.value.body].filter(Boolean).join('\n\n')
})

async function selectCommit(commit: GitCommit): Promise<void> {
  const chainStart = collapsedChainStart(commit.hash)
  if (chainStart) {
    expandedChains.value = new Set(expandedChains.value).add(chainStart)
    return
  }
  selected.value = commit
  detailError.value = ''
  const cached = detailCache.get(commit.hash)
  if (cached) {
    selected.value = cached
    return
  }
  if (commit.body) {
    detailCache.set(commit.hash, commit)
    return
  }
  detailLoading.value = true
  try {
    const full = await getProjectGitCommit(
      props.project.name,
      commit.hash,
      commit.repo || null
    )
    detailCache.set(commit.hash, full)
    if (selected.value?.hash === commit.hash) selected.value = full
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    detailError.value = messageOf(err)
  } finally {
    detailLoading.value = false
  }
}

async function copyDetail(text: string, label: string): Promise<void> {
  if (!text) return
  const ok = await copyText(text)
  show(ok ? `已复制${label}` : '复制失败')
}

function onSaved(saved: GitHistory): void {
  history.value = saved
  selected.value = null
  detailCache.clear()
  importOpen.value = false
  show(`已导入 ${saved.commits.length} 条提交`)
}

async function clear(): Promise<void> {
  if (clearing.value) return
  clearing.value = true
  try {
    await deleteProjectGit(props.project.name, activeRepo.value || null)
    history.value = await getProjectGit(props.project.name)
    selected.value = null
    detailCache.clear()
    clearOpen.value = false
    show('已清空 Git 历史')
  } catch (err) {
    handleError(err)
  } finally {
    clearing.value = false
  }
}

function resetFilters(): void {
  author.value = ''
  from.value = ''
  to.value = ''
}

function selectRepo(repoId: string): void {
  if (activeRepo.value === repoId) return
  activeRepo.value = repoId
  activeBranch.value = null
  selected.value = null
  resetFilters()
}

function selectBranch(branch: GitBranch & { repo: string }): void {
  if (
    activeBranch.value?.repo === branch.repo
    && activeBranch.value?.name === branch.name
  ) {
    clearBranch()
    return
  }
  activeRepo.value = branch.repo
  activeBranch.value = { repo: branch.repo, name: branch.name, tip: branch.tip }
  selected.value = null
  resetFilters()
}

function clearBranch(): void {
  if (!activeBranch.value) return
  activeBranch.value = null
  selected.value = null
  resetFilters()
}

function fileStatusClass(status: string): string {
  return {
    A: 'text-[#16a34a]',
    M: 'text-[#d97706]',
    D: 'text-[#dc2626]',
    R: 'text-[#a855f7]',
    C: 'text-[#0891b2]'
  }[status] ?? 'text-[#a1a1aa] dark:text-[#a1a1a1]'
}

function isStale(importedAt: string | null): boolean {
  if (!importedAt) return true
  const time = new Date(importedAt).getTime()
  if (Number.isNaN(time)) return true
  return Date.now() - time > 6 * 60 * 60 * 1000
}

async function syncNow(): Promise<void> {
  if (!activeRepoMeta.value?.localPath || syncing.value) return
  syncing.value = true
  try {
    const result = await syncProjectGit(props.project.name, activeRepo.value)
    history.value = await getProjectGit(props.project.name)
    show(`已同步 ${result.commitCount} 条提交`)
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    show(messageOf(err))
  } finally {
    syncing.value = false
  }
}

async function autoSync(): Promise<void> {
  if (!standalone) return
  const stale = repos.value.filter(
    (repo) => repo.localPath && isStale(repo.importedAt)
  )
  if (!stale.length) return
  let synced = 0
  for (const repo of stale) {
    try {
      await syncProjectGit(props.project.name, repo.id)
      synced += 1
    } catch {
      // 单个仓库失败不阻断面板打开
    }
  }
  if (synced > 0) {
    history.value = await getProjectGit(props.project.name)
    show(`已从本地仓库同步 ${synced} 个仓库的提交`)
  }
}

let previousFocus: HTMLElement | null = null

onMounted(async () => {
  previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
  lockBodyScroll()
  await load()
  await autoSync()
})

onUnmounted(() => {
  unlockBodyScroll()
  if (previousFocus?.isConnected) previousFocus.focus()
})
</script>

<template>
  <div
    class="ws-modal-overlay fixed inset-0 z-[1000] flex items-center justify-center bg-black/40 p-4 sm:p-6 dark:bg-black/60"
    @mousedown.self="emit('close')"
  >
    <div
      class="ws-modal flex h-[min(88dvh,840px)] max-h-[calc(100dvh-2rem)] w-full max-w-[1180px] flex-col overflow-hidden rounded-xl border border-black/[0.10] bg-white shadow-[0_24px_80px_rgba(0,0,0,0.22)] dark:border-white/10 dark:bg-[#111111]"
      role="dialog"
      aria-modal="true"
      aria-label="Git 历史"
    >
      <header class="flex items-center gap-2 border-b border-black/[0.06] px-4 py-3 dark:border-white/[0.08]">
        <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-black/[0.05] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">
          <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M4 3.5v9M4 7h5a3 3 0 003-3V3.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
            <circle cx="4" cy="3" r="1.5" stroke="currentColor" stroke-width="1.3" />
            <circle cx="4" cy="13" r="1.5" stroke="currentColor" stroke-width="1.3" />
            <circle cx="12" cy="3" r="1.5" stroke="currentColor" stroke-width="1.3" />
          </svg>
        </span>
        <div class="min-w-0">
          <h2 class="text-[15px] font-semibold tracking-[-0.01em]">Git 历史</h2>
          <p class="truncate text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
            {{ project.title }}<template v-if="activeRepoMeta && activeRepoMeta.name !== project.title"> · {{ activeRepoMeta.name }}</template>
            <template v-if="activeBranch"> · {{ activeBranch.name }}</template>
            · {{ commits.length }} 次提交
            <template v-if="activeRepoMeta?.importedAt"> · 导入于 {{ formatDateTime(activeRepoMeta.importedAt) }}</template>
            <template v-else-if="!activeRepoMeta && history?.importedAt"> · 导入于 {{ formatDateTime(history.importedAt) }}</template>
          </p>
        </div>
        <div class="ml-auto flex shrink-0 items-center gap-1">
          <Button v-if="canSync" size="sm" variant="secondary" :disabled="syncing" @click="syncNow">
            {{ syncing ? '同步中…' : '同步' }}
          </Button>
          <Button size="sm" variant="secondary" :disabled="loading" @click="importOpen = true">
            导入 git log
          </Button>
          <Button
            size="sm"
            variant="ghost"
            :disabled="!commits.length || clearing"
            @click="clearOpen = true"
          >清空</Button>
          <Button size="icon" variant="ghost" aria-label="关闭" @click="emit('close')">
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
          </Button>
        </div>
      </header>

      <div
        v-if="repos.length"
        class="flex flex-wrap items-center gap-1 border-b border-black/[0.06] px-4 py-2 dark:border-white/[0.08]"
      >
        <button
          type="button"
          class="rounded-lg px-2.5 py-1 text-[12px] font-medium transition-colors"
          :class="activeRepo === ''
            ? 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.12] dark:text-[#ededed]'
            : 'text-[#52525b] hover:bg-black/[0.04] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]'"
          @click="selectRepo('')"
        >全部</button>
        <button
          v-for="repo in repos"
          :key="repo.id"
          type="button"
          class="flex max-w-[240px] items-center gap-1.5 rounded-lg px-2.5 py-1 text-[12px] font-medium transition-colors"
          :class="activeRepo === repo.id
            ? 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.12] dark:text-[#ededed]'
            : 'text-[#52525b] hover:bg-black/[0.04] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]'"
          @click="selectRepo(repo.id)"
        >
          <span class="truncate">{{ repo.name }}</span>
          <span class="shrink-0 tabular-nums opacity-60">{{ repo.commitCount }}</span>
        </button>
      </div>

      <div class="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-black/[0.06] px-4 py-2 text-[12px] dark:border-white/[0.08]">
        <span class="tabular-nums text-[#52525b] dark:text-[#a1a1a1]">
          显示 {{ filtered.length }} / {{ commits.length }} 条
        </span>
        <input
          v-model="author"
          type="text"
          placeholder="按作者筛选"
          class="h-8 w-[140px] rounded-full border border-black/[0.08] bg-white/80 px-3 text-[12px] outline-none placeholder:text-[#18181b]/35 focus:border-black/20 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:placeholder:text-[#ededed]/30"
        />
        <label class="flex items-center gap-1 text-[#52525b] dark:text-[#a1a1a1]">
          从
          <input
            v-model="from"
            type="date"
            class="h-8 rounded-lg border border-black/[0.08] bg-white/80 px-2 text-[12px] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]"
          />
        </label>
        <label class="flex items-center gap-1 text-[#52525b] dark:text-[#a1a1a1]">
          到
          <input
            v-model="to"
            type="date"
            class="h-8 rounded-lg border border-black/[0.08] bg-white/80 px-2 text-[12px] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]"
          />
        </label>
        <button
          v-if="author || from || to"
          type="button"
          class="rounded-full px-2 py-1 text-[11px] text-[#18181b] hover:bg-black/[0.05] dark:text-[#ededed]"
          @click="resetFilters"
        >清除筛选</button>
        <button
          type="button"
          class="ml-auto rounded-full px-2 py-1 text-[11px] transition-colors"
          :class="collapseLinear
            ? 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]'
            : 'text-[#52525b] hover:bg-black/[0.05] dark:text-[#a1a1a1]'"
          @click="collapseLinear = !collapseLinear"
        >{{ collapseLinear ? '已折叠线性历史' : '折叠线性历史' }}</button>
      </div>

      <div class="flex min-h-0 flex-1">
        <aside
          v-if="hasBranches"
          class="hidden w-[190px] shrink-0 overflow-y-auto border-r border-black/[0.06] p-2 dark:border-white/[0.08] lg:block"
        >
          <div class="flex items-center gap-1">
            <input
              v-model="branchQuery"
              type="search"
              placeholder="搜索分支"
              class="h-7 min-w-0 flex-1 rounded-md border border-black/[0.08] bg-white px-2 text-[11px] outline-none placeholder:text-[#18181b]/35 focus:border-black/20 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:placeholder:text-[#ededed]/30"
            />
            <button
              type="button"
              class="grid h-7 w-6 shrink-0 place-items-center rounded-md text-[#52525b] transition-colors hover:bg-black/[0.05] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
              title="折叠全部分支组"
              @click="collapseAllGroups"
            >
              <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M4 6l4 4 4-4" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <button
              type="button"
              class="grid h-7 w-6 shrink-0 place-items-center rounded-md text-[#52525b] transition-colors hover:bg-black/[0.05] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
              title="展开全部分支组"
              @click="expandAllGroups"
            >
              <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M4 10l4-4 4 4" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
          </div>
          <button
            type="button"
            class="mt-1 w-full rounded-lg px-2 py-1.5 text-left text-[12px] font-medium transition-colors"
            :class="!activeBranch
              ? 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.12] dark:text-[#ededed]'
              : 'text-[#52525b] hover:bg-black/[0.04] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]'"
            @click="clearBranch"
          >全部分支</button>
          <div v-for="group in visibleBranchGroups" :key="group.key" class="mt-2">
            <button
              type="button"
              class="flex w-full items-center gap-1 rounded-md px-1.5 py-1 text-left transition-colors hover:bg-black/[0.04] dark:hover:bg-white/[0.06]"
              @click="toggleGroup(group.key)"
            >
              <svg
                class="h-3 w-3 shrink-0 text-[#a1a1aa] transition-transform dark:text-[#a1a1a1]"
                :class="isGroupCollapsed(group.key) && !branchQuery ? '' : 'rotate-90'"
                viewBox="0 0 16 16"
                fill="none"
                aria-hidden="true"
              >
                <path d="M6 4l4 4-4 4" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
              <span class="text-[10px] font-medium uppercase tracking-[0.08em] text-[#a1a1aa] dark:text-[#a1a1a1]">
                {{ group.label }}
              </span>
            </button>
            <button
              v-for="branch in group.items"
              v-show="!isGroupCollapsed(group.key) || branchQuery"
              :key="`${group.key}:${branch.name}`"
              type="button"
              class="mt-0.5 flex w-full items-center gap-1 rounded-lg px-2 py-1.5 text-left text-[12px] transition-colors"
              :class="activeBranch?.repo === branch.repo && activeBranch?.name === branch.name
                ? 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.12] dark:text-[#ededed]'
                : 'text-[#52525b] hover:bg-black/[0.04] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]'"
              :title="branch.name"
              @click="selectBranch(branch)"
            >
              <span class="truncate">{{ branch.name }}</span>
              <span
                v-if="branch.current"
                class="shrink-0 rounded bg-black/[0.06] px-1 text-[9px] text-[#18181b]/70 dark:bg-white/[0.10] dark:text-[#ededed]/70"
              >当前</span>
              <span v-if="branch.ahead" class="shrink-0 text-[10px] text-[#16a34a]">↑{{ branch.ahead }}</span>
              <span v-if="branch.behind" class="shrink-0 text-[10px] text-[#d97706]">↓{{ branch.behind }}</span>
            </button>
          </div>
        </aside>

        <div class="min-w-0 flex-1 overflow-y-auto px-2 py-3">
          <p v-if="error" class="m-4 rounded-xl bg-[#dc2626]/[0.08] px-4 py-3 text-[13px] text-[#dc2626]">
            {{ error }}
          </p>
          <div v-else-if="loading" class="space-y-3 p-4">
            <div
              v-for="index in 6"
              :key="index"
              class="h-10 animate-pulse rounded-lg bg-black/[0.04] dark:bg-white/[0.06]"
            ></div>
          </div>
          <GitGraph
            v-else-if="visibleCommits.length"
            :commits="visibleCommits"
            :selected-hash="selected?.hash"
            :repo-names="activeRepo ? {} : repoNames"
            @select="selectCommit"
          />
          <div
            v-else
            class="flex flex-col items-center gap-2 px-6 py-16 text-center"
          >
            <p class="text-[14px] font-medium text-[#18181b] dark:text-[#ededed]">
              {{ commits.length ? '没有符合条件的提交' : '还没有导入 Git 历史' }}
            </p>
            <p class="max-w-[420px] text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
              {{ commits.length
                ? '换个作者或日期范围试试。'
                : activeRepoMeta?.localPath
                  ? '这个仓库配置了本地文件夹，点「同步」即可读取提交；也可以在本地执行 git log 后粘贴导入。'
                  : '在本地仓库执行 git log 命令，把输出粘贴进来。周报、月报、年终总结会自动带上统计周期内的提交。' }}
            </p>
            <Button
              v-if="!commits.length && activeRepoMeta?.localPath"
              size="sm"
              variant="primary"
              class="mt-1"
              :disabled="syncing"
              @click="syncNow"
            >{{ syncing ? '同步中…' : '从本地仓库同步' }}</Button>
            <Button v-else-if="!commits.length" size="sm" variant="primary" class="mt-1" @click="importOpen = true">
              导入 git log
            </Button>
          </div>
        </div>

        <aside class="hidden w-[340px] shrink-0 overflow-y-auto border-l border-black/[0.06] p-4 dark:border-white/[0.08] lg:block">
          <template v-if="selected">
            <div class="flex items-start gap-2">
              <div class="min-w-0 flex-1">
                <h3 class="text-[14px] font-semibold leading-snug">{{ selected.subject }}</h3>
                <p class="mt-1 text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
                  {{ selected.author || '未知作者' }} · {{ selected.authoredAt ? formatDateTime(selected.authoredAt) : '时间未知' }}
                </p>
              </div>
              <button
                type="button"
                class="shrink-0 rounded-full px-1.5 text-[16px] leading-none text-[#a1a1aa] hover:bg-black/[0.05] hover:text-[#18181b] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                aria-label="关闭详情"
                @click="selected = null"
              >×</button>
            </div>

            <div v-if="selected.refs.length" class="mt-2 flex flex-wrap gap-1">
              <span
                v-for="ref in selected.refs"
                :key="`detail-${ref}`"
                class="rounded-full bg-black/[0.06] px-1.5 py-[1px] text-[10px] text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]"
              >{{ refLabel(ref) }}</span>
            </div>

            <div v-if="standalone && selected.files?.length" class="mt-3">
              <p class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">
                改动文件（{{ selected.files.length }}）
              </p>
              <ul class="mt-1 flex flex-col gap-1">
                <li
                  v-for="file in selected.files"
                  :key="`${file.status}:${file.oldPath ?? ''}:${file.path}`"
                  class="flex items-start gap-1.5 text-[11px] leading-snug"
                >
                  <span
                    class="mt-[1px] w-4 shrink-0 text-center font-mono font-semibold"
                    :class="fileStatusClass(file.status)"
                  >{{ file.status }}</span>
                  <span class="min-w-0 break-all font-mono text-[#52525b] dark:text-[#a1a1a1]">
                    <template v-if="file.oldPath">{{ file.oldPath }} → </template>{{ file.path }}
                  </span>
                </li>
              </ul>
            </div>
            <p
              v-else-if="standalone && !detailLoading"
              class="mt-3 text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]"
            >没有文件变更信息（旧数据或手动导入）</p>

            <p v-if="detailLoading" class="mt-4 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">正在读取提交正文…</p>
            <p v-else-if="detailError" class="mt-4 rounded-lg bg-[#dc2626]/[0.08] px-3 py-2 text-[12px] text-[#dc2626]">{{ detailError }}</p>
            <pre
              v-else
              class="mt-3 max-h-[320px] overflow-y-auto whitespace-pre-wrap break-words rounded-lg bg-black/[0.03] p-3 font-mono text-[12px] leading-relaxed text-[#18181b] dark:bg-white/[0.05] dark:text-[#ededed]"
            >{{ selected.body || '这条提交没有正文，只有标题。' }}</pre>

            <div class="mt-3 flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" @click="copyDetail(selected.hash, ' hash')">复制 hash</Button>
              <Button size="sm" variant="secondary" @click="copyDetail(fullMessage, '全文')">复制全文</Button>
            </div>
            <p class="mt-3 break-all font-mono text-[10px] text-[#a1a1aa] dark:text-[#a1a1a1]">{{ selected.hash }}</p>
            <p v-if="selected.parents.length" class="mt-1 break-all font-mono text-[10px] text-[#a1a1aa] dark:text-[#a1a1a1]">
              父提交：{{ selected.parents.join('、') }}
            </p>
          </template>
          <div v-else class="flex h-full flex-col items-center justify-center gap-1 text-center">
            <p class="text-[13px] font-medium text-[#18181b] dark:text-[#ededed]">点击左侧提交</p>
            <p class="text-[11px] leading-relaxed text-[#a1a1aa] dark:text-[#a1a1a1]">
              {{ standalone ? '查看提交说明、改动文件、作者、时间和 refs' : '查看完整提交说明、作者、时间和 refs' }}
            </p>
          </div>
        </aside>
      </div>

      <footer class="border-t border-black/[0.06] px-4 py-2 text-[11px] text-[#a1a1aa] dark:border-white/[0.08] dark:text-[#a1a1a1]">
        手动导入的快照；重新导入默认保留已有提交并去重。报告按提交作者时间归入统计周期。
      </footer>
    </div>
  </div>

  <GitImportDialog
    v-if="importOpen"
    :project="project"
    :commits="commits"
    :repo="activeRepo"
    :repos="repos"
    @close="importOpen = false"
    @saved="onSaved"
    @unauthorized="emit('unauthorized')"
  />

  <ConfirmDialog
    v-if="clearOpen"
    title="清空 Git 历史"
    :message="activeRepoMeta
      ? `清空「${activeRepoMeta.name}」的提交历史？清空后不会出现在报告素材里，需要时可以重新同步或导入。`
      : '清空这个项目全部仓库的提交历史？清空后不会出现在报告素材里，需要时可以重新同步或导入。'"
    confirm-text="清空"
    @confirm="clear"
    @close="clearOpen = false"
  />

  <Toast :message="toast" />
</template>
