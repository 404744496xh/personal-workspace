<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ApiError, deleteProjectGit, getProjectGit } from '../api'
import type { GitHistory, Project } from '../types'
import { filterGitCommits } from '../gitHistory'
import { formatDateTime, messageOf } from '../utils'
import { useToast } from '../lib/toast'
import GitGraph from './GitGraph.vue'
import GitImportDialog from './GitImportDialog.vue'
import ConfirmDialog from './ConfirmDialog.vue'
import Toast from './Toast.vue'
import Button from './ui/Button.vue'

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
const { toast, show } = useToast()

const commits = computed(() => history.value?.commits ?? [])
const filtered = computed(() => filterGitCommits(commits.value, {
  author: author.value,
  from: from.value,
  to: to.value
}))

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

function onSaved(saved: GitHistory): void {
  history.value = saved
  importOpen.value = false
  show(`已导入 ${saved.commits.length} 条提交`)
}

async function clear(): Promise<void> {
  if (clearing.value) return
  clearing.value = true
  try {
    await deleteProjectGit(props.project.name)
    history.value = {
      project: props.project.name,
      importedAt: null,
      commits: []
    }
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

onMounted(load)
</script>

<template>
  <div
    class="fixed inset-0 z-[1000] flex items-center justify-center bg-black/40 p-4 backdrop-blur-[2px] dark:bg-black/60"
    @mousedown.self="emit('close')"
  >
    <div
      class="flex h-[min(88vh,840px)] w-full max-w-[1180px] flex-col overflow-hidden rounded-[16px] border border-white/30 bg-white/[0.96] shadow-[0_24px_80px_rgba(0,0,0,0.22)] backdrop-blur-xl saturate-[180%] dark:border-white/10 dark:bg-[#1c1c1e]/[0.97]"
      role="dialog"
      aria-modal="true"
      aria-label="Git 历史"
    >
      <header class="flex items-center gap-2 border-b border-black/[0.06] px-4 py-3 dark:border-white/[0.08]">
        <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-black/[0.05] text-[#6e6e73] dark:bg-white/[0.08] dark:text-[#98989d]">
          <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M4 3.5v9M4 7h5a3 3 0 003-3V3.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
            <circle cx="4" cy="3" r="1.5" stroke="currentColor" stroke-width="1.3" />
            <circle cx="4" cy="13" r="1.5" stroke="currentColor" stroke-width="1.3" />
            <circle cx="12" cy="3" r="1.5" stroke="currentColor" stroke-width="1.3" />
          </svg>
        </span>
        <div class="min-w-0">
          <h2 class="text-[15px] font-semibold tracking-[-0.01em]">Git 历史</h2>
          <p class="truncate text-[11px] text-[#6e6e73] dark:text-[#98989d]">
            {{ project.title }} · {{ commits.length }} 次提交
            <template v-if="history?.importedAt"> · 导入于 {{ formatDateTime(history.importedAt) }}</template>
          </p>
        </div>
        <div class="ml-auto flex shrink-0 items-center gap-1">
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

      <div class="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-black/[0.06] px-4 py-2 text-[12px] dark:border-white/[0.08]">
        <span class="tabular-nums text-[#6e6e73] dark:text-[#98989d]">
          显示 {{ filtered.length }} / {{ commits.length }} 条
        </span>
        <input
          v-model="author"
          type="text"
          placeholder="按作者筛选"
          class="h-8 w-[140px] rounded-full border border-black/[0.08] bg-white/80 px-3 text-[12px] outline-none placeholder:text-[#1d1d1f]/35 focus:border-[#007AFF]/50 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#f5f5f7] dark:placeholder:text-[#f5f5f7]/30"
        />
        <label class="flex items-center gap-1 text-[#6e6e73] dark:text-[#98989d]">
          从
          <input
            v-model="from"
            type="date"
            class="h-8 rounded-lg border border-black/[0.08] bg-white/80 px-2 text-[12px] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#f5f5f7]"
          />
        </label>
        <label class="flex items-center gap-1 text-[#6e6e73] dark:text-[#98989d]">
          到
          <input
            v-model="to"
            type="date"
            class="h-8 rounded-lg border border-black/[0.08] bg-white/80 px-2 text-[12px] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#f5f5f7]"
          />
        </label>
        <button
          v-if="author || from || to"
          type="button"
          class="rounded-full px-2 py-1 text-[11px] text-[#007AFF] hover:bg-[#007AFF]/[0.08] dark:text-[#64B5FF]"
          @click="resetFilters"
        >清除筛选</button>
      </div>

      <div class="min-h-0 flex-1 overflow-y-auto px-2 py-3">
        <p v-if="error" class="m-4 rounded-xl bg-[#FF3B30]/[0.08] px-4 py-3 text-[13px] text-[#FF3B30]">
          {{ error }}
        </p>
        <div v-else-if="loading" class="space-y-3 p-4">
          <div
            v-for="index in 6"
            :key="index"
            class="h-10 animate-pulse rounded-lg bg-black/[0.04] dark:bg-white/[0.06]"
          ></div>
        </div>
        <GitGraph v-else-if="filtered.length" :commits="filtered" />
        <div
          v-else
          class="flex flex-col items-center gap-2 px-6 py-16 text-center"
        >
          <p class="text-[14px] font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">
            {{ commits.length ? '没有符合条件的提交' : '还没有导入 Git 历史' }}
          </p>
          <p class="max-w-[420px] text-[12px] leading-relaxed text-[#6e6e73] dark:text-[#98989d]">
            {{ commits.length
              ? '换个作者或日期范围试试。'
              : '在本地仓库执行 git log 命令，把输出粘贴进来。周报、月报、年终总结会自动带上统计周期内的提交。' }}
          </p>
          <Button v-if="!commits.length" size="sm" variant="primary" class="mt-1" @click="importOpen = true">
            导入 git log
          </Button>
        </div>
      </div>

      <footer class="border-t border-black/[0.06] px-4 py-2 text-[11px] text-[#8e8e93] dark:border-white/[0.08] dark:text-[#98989d]">
        手动导入的快照；重新导入默认保留已有提交并去重。报告按提交作者时间归入统计周期。
      </footer>
    </div>
  </div>

  <GitImportDialog
    v-if="importOpen"
    :project="project"
    :commits="commits"
    @close="importOpen = false"
    @saved="onSaved"
    @unauthorized="emit('unauthorized')"
  />

  <ConfirmDialog
    v-if="clearOpen"
    title="清空 Git 历史"
    message="清空后这个项目的提交不会出现在报告素材里，需要时重新导入即可。"
    confirm-text="清空"
    @confirm="clear"
    @close="clearOpen = false"
  />

  <Toast :message="toast" />
</template>
