<script setup lang="ts">
import { computed, ref } from 'vue'
import { ApiError, saveProjectGit } from '../api'
import type { GitCommit, GitHistory, Project } from '../types'
import { GIT_LOG_COMMAND, parseGitLog } from '../gitHistory'
import { copyText, messageOf } from '../utils'
import Modal from './ui/Modal.vue'
import Button from './ui/Button.vue'
import Textarea from './ui/Textarea.vue'

const props = defineProps<{
  project: Project
  commits: GitCommit[]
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

const parsed = computed(() => parseGitLog(text.value))
const resulting = computed(() => {
  if (!merge.value) return parsed.value.commits
  const byHash = new Map<string, GitCommit>()
  for (const commit of props.commits) byHash.set(commit.hash, commit)
  for (const commit of parsed.value.commits) byHash.set(commit.hash, commit)
  return [...byHash.values()].sort((a, b) => b.authoredAt.localeCompare(a.authoredAt))
})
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

async function save(): Promise<void> {
  if (saving.value || !parsed.value.commits.length) return
  saving.value = true
  error.value = ''
  try {
    const history = await saveProjectGit(props.project.name, resulting.value)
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
          <p class="text-[12px] font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">1. 在仓库里执行</p>
          <Button size="sm" variant="ghost" class="ml-auto" @click="copyCommand">
            {{ copied ? '已复制' : '复制命令' }}
          </Button>
        </div>
        <code class="mt-2 block select-all break-all rounded-lg bg-black/[0.05] px-2.5 py-2 font-mono text-[12px] leading-relaxed text-[#1d1d1f] dark:bg-black/30 dark:text-[#f5f5f7]">{{ GIT_LOG_COMMAND }}</code>
        <p class="mt-2 text-[11px] leading-relaxed text-[#8e8e93] dark:text-[#98989d]">
          把输出粘贴到下面。只导入自己的提交可以加
          <code class="font-mono">--author="你的名字"</code>；也兼容
          <code class="font-mono">git log --graph --oneline --decorate</code>
          （没有父提交，只能画单线）。
        </p>
      </section>

      <section>
        <p class="mb-1.5 text-[12px] font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">2. 粘贴 git log</p>
        <Textarea
          v-model="text"
          class="min-h-[180px] font-mono text-[12px]"
          placeholder="粘贴 git log 输出，每行一条提交"
          :disabled="saving"
        />
      </section>

      <section class="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-[#6e6e73] dark:text-[#98989d]">
        <span>识别 <b class="text-[#1d1d1f] dark:text-[#f5f5f7]">{{ parsed.commits.length }}</b> 条提交</span>
        <span v-if="parsed.skipped">跳过 {{ parsed.skipped }} 行无法识别</span>
        <span v-if="dateRange">{{ dateRange }}</span>
        <label class="ml-auto inline-flex cursor-pointer items-center gap-1.5">
          <input v-model="merge" type="checkbox" class="h-3.5 w-3.5 accent-[#007AFF]" />
          保留已有历史（合并去重）
        </label>
      </section>

      <p v-if="error" class="rounded-lg bg-[#FF3B30]/[0.08] px-3 py-2 text-[12px] text-[#FF3B30]">
        {{ error }}
      </p>
    </div>

    <footer class="ws-modal-footer mt-5 flex items-center justify-end gap-2">
      <span class="mr-auto text-[11px] text-[#8e8e93] dark:text-[#98989d]">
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
