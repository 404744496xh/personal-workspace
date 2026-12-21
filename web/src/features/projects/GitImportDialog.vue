<script setup lang="ts">
import { computed, ref } from 'vue'
import { ApiError } from '../../shared/api'
import { saveProjectGit } from './api'
import type { GitCommit, GitHistory, GitRepoSummary, Project } from './types'
import { GIT_LOG_CMD_COMMAND, GIT_LOG_COMMAND, GIT_LOG_FILE_COMMAND, parseGitLog } from './gitHistory'
import { copyText, messageOf } from '../../shared/utils'
import Modal from '../../shared/components/ui/Modal.vue'
import Button from '../../shared/components/ui/Button.vue'
import Textarea from '../../shared/components/ui/Textarea.vue'

const props = defineProps<{
  project: Project
  commits: GitCommit[]
  repo?: string
  repos?: GitRepoSummary[]
}>()

const emit = defineEmits<{
  close: []
  saved: [history: GitHistory]
  unauthorized: []
}>()

const text = ref('')
const merge = ref(true)
const saving = ref(false)
const error = ref('')
const copied = ref(false)
const fileName = ref('')
const targetRepo = ref(
  props.repo || (props.repos?.length ? props.repos[0].id : '')
)
const needsRepo = computed(() => (props.repos?.length ?? 0) > 0)

const parsed = computed(() => parseGitLog(text.value))
const resulting = computed(() => {
  if (!merge.value) return parsed.value.commits
  const byHash = new Map<string, GitCommit>()
  for (const commit of props.commits) byHash.set(commit.hash, commit)
  for (const commit of parsed.value.commits) byHash.set(commit.hash, commit)
  return [...byHash.values()].sort((a, b) => b.authoredAt.localeCompare(a.authoredAt))
})
const undatedCount = computed(() =>
  parsed.value.commits.filter((commit) => !commit.authoredAt).length)
const bodyCount = computed(() =>
  parsed.value.commits.filter((commit) => commit.body).length)
const dateRange = computed(() => {
  const days = parsed.value.commits
    .map((commit) => commit.authoredAt.slice(0, 10))
    .filter(Boolean)
  if (!days.length) return ''
  return `${days[days.length - 1]} ~ ${days[0]}`
})

async function copyCommand(): Promise<void> {
  const ok = await copyText(GIT_LOG_COMMAND)
  copied.value = ok
  if (ok) window.setTimeout(() => { copied.value = false }, 1500)
}

async function onFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    text.value = await file.text()
    fileName.value = file.name
    error.value = ''
  } catch {
    error.value = '读取文件失败，请确认文件是 UTF-8 文本'
  } finally {
    input.value = ''
  }
}

async function save(): Promise<void> {
  if (saving.value || !parsed.value.commits.length) return
  if (needsRepo.value && !targetRepo.value) {
    error.value = '请选择要导入的仓库'
    return
  }
  saving.value = true
  error.value = ''
  try {
    const history = await saveProjectGit(
      props.project.name,
      resulting.value,
      targetRepo.value || null
    )
    emit('saved', history)
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    error.value = messageOf(err)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal title="导入 Git 历史" size="wide" class="max-w-[900px]" @close="emit('close')">
    <div class="space-y-3 text-[13px]">
      <section class="rounded-xl border border-black/[0.06] bg-black/[0.02] p-3 dark:border-white/[0.08] dark:bg-white/[0.03]">
        <div class="flex items-center gap-2">
          <p class="text-[12px] font-medium text-[#18181b] dark:text-[#ededed]">1. 在仓库里执行</p>
          <Button size="sm" variant="ghost" class="ml-auto" @click="copyCommand">
            {{ copied ? '已复制' : '复制命令' }}
          </Button>
        </div>
        <code class="mt-2 block select-all break-all rounded-lg bg-black/[0.05] px-2.5 py-2 font-mono text-[12px] leading-relaxed text-[#18181b] dark:bg-black/30 dark:text-[#ededed]">{{ GIT_LOG_COMMAND }}</code>
        <p class="mt-2 text-[11px] leading-relaxed text-[#a1a1aa] dark:text-[#a1a1a1]">
          上面是 PowerShell 命令（已设置 UTF-8，避免 `git | clip` 把中文变成 ?）。cmd 用这条：
          <code class="mt-1 block select-all break-all rounded bg-black/[0.05] px-2 py-1 font-mono text-[11px] dark:bg-black/30">{{ GIT_LOG_CMD_COMMAND }}</code>
          已带 <code class="font-mono">chcp 65001</code>，避免中文变成 <code class="font-mono">?</code>；
          如果粘贴后仍然换行错乱或中文丢失，改用文件方式：
          <code class="mt-1 block select-all break-all rounded bg-black/[0.05] px-2 py-1 font-mono text-[11px] dark:bg-black/30">{{ GIT_LOG_FILE_COMMAND }}</code>
          新命令每段以 <code class="font-mono">@@@GIT-COMMIT@@@</code> 开头，字段用
          <code class="font-mono">@@F@@</code> 分隔，正文从下一行开始；这些标记是可见的，不会在剪贴板里丢。
          旧命令只导入标题，点开详情也只有标题。
          只导入自己的提交可以加 <code class="font-mono">--author="你的名字"</code>；也兼容
          <code class="font-mono">git log --graph --oneline --decorate</code>
          （没有父提交、没有作者时间，只能画单线，报告不会计入这些提交）。
        </p>
      </section>

      <section v-if="needsRepo" class="flex flex-wrap items-center gap-2">
        <span class="text-[12px] font-medium text-[#18181b] dark:text-[#ededed]">导入到</span>
        <select
          v-model="targetRepo"
          class="h-9 rounded-lg border border-black/[0.08] bg-white px-2 text-[13px] text-[#18181b] outline-none dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]"
        >
          <option v-for="item in repos" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select>
        <span class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">只写入选中的仓库，其他仓库的历史不变</span>
      </section>

      <section>
        <p class="mb-1.5 text-[12px] font-medium text-[#18181b] dark:text-[#ededed]">2. 粘贴 git log</p>
        <Textarea
          v-model="text"
          class="min-h-[180px] font-mono text-[12px]"
          placeholder="粘贴 git log 输出，或直接选择 git-log.txt"
          :disabled="saving"
        />
        <div class="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
          <label class="cursor-pointer rounded-full bg-black/[0.05] px-3 py-1.5 font-medium text-[#18181b] transition-colors hover:bg-black/[0.08] dark:bg-white/[0.08] dark:text-[#ededed] dark:hover:bg-white/[0.12]">
            选择 git-log.txt
            <input type="file" accept=".txt,.log" class="hidden" :disabled="saving" @change="onFile" />
          </label>
          <span class="text-[#a1a1aa] dark:text-[#a1a1a1]">
            {{ fileName || '文件按 UTF-8 读取，不经过剪贴板' }}
          </span>
        </div>
      </section>

      <section class="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
        <span>识别 <b class="text-[#18181b] dark:text-[#ededed]">{{ parsed.commits.length }}</b> 条提交</span>
        <span v-if="parsed.skipped">跳过 {{ parsed.skipped }} 行无法识别</span>
        <span v-if="bodyCount">其中 {{ bodyCount }} 条含完整说明</span>
        <span v-if="undatedCount">其中 {{ undatedCount }} 条没有作者时间，报告不会计入</span>
        <span v-if="dateRange">{{ dateRange }}</span>
        <label class="ml-auto inline-flex cursor-pointer items-center gap-1.5">
          <input v-model="merge" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b]" />
          保留已有历史（合并去重）
        </label>
      </section>

      <p v-if="error" class="rounded-lg bg-[#dc2626]/[0.08] px-3 py-2 text-[12px] text-[#dc2626]">
        {{ error }}
      </p>
    </div>

    <footer class="ws-modal-footer mt-5 flex items-center justify-end gap-2">
      <span class="mr-auto text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
        保存后共 {{ resulting.length }} 条
      </span>
      <Button variant="ghost" :disabled="saving" @click="emit('close')">取消</Button>
      <Button
        variant="primary"
        :disabled="saving || !parsed.commits.length"
        @click="save"
      >{{ saving ? '保存中…' : '导入' }}</Button>
    </footer>
  </Modal>
</template>
