<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Modal from '../../shared/components/ui/Modal.vue'
import { formatDateTime, messageOf } from '../../shared/utils'
import { listDiagrams } from './api'
import type { DiagramPurpose, DiagramSummary } from './types'

const props = defineProps<{
  projects?: { name: string; title: string }[]
  purpose?: DiagramPurpose
}>()

const emit = defineEmits<{
  select: [diagram: DiagramSummary]
  'insert-raw': [content: string]
  close: []
}>()

const diagrams = ref<DiagramSummary[]>([])
const loading = ref(true)
const error = ref('')
const keyword = ref('')
const fileError = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

const projectTitles = computed(() => new Map(
  (props.projects ?? []).map((project) => [project.name, project.title])))

const filtered = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  if (!term) return diagrams.value
  return diagrams.value.filter((diagram) => {
    const projectTitle = projectTitles.value.get(diagram.project ?? '') ?? ''
    return [diagram.title, diagram.module ?? '', projectTitle]
      .some((value) => value.toLowerCase().includes(term))
  })
})

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    diagrams.value = await listDiagrams({ purpose: props.purpose ?? 'work' })
  } catch (err) {
    error.value = messageOf(err)
  } finally {
    loading.value = false
  }
}

function pickFile(): void {
  fileInput.value?.click()
}

async function onFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  fileError.value = ''
  try {
    const text = await file.text()
    const parsed = JSON.parse(text)
    if (!parsed || !Array.isArray(parsed.elements)) {
      throw new Error('不是 .excalidraw 文件')
    }
    emit('insert-raw', text)
  } catch (err) {
    fileError.value = `导入失败：${messageOf(err)}`
  }
}

onMounted(load)
</script>

<template>
  <Modal title="插入 Excalidraw 图" size="wide" @close="emit('close')">
    <div class="flex flex-col gap-3">
      <p class="text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
        选择工作台里已保存的图，会以引用方式插入文档；修改原图后文档里的渲染结果同步更新。也可以直接导入本地 .excalidraw 文件内嵌到正文。
      </p>

      <div class="flex flex-wrap items-center gap-2">
        <div class="relative min-w-[180px] flex-1">
          <Input v-model="keyword" placeholder="搜索图标题、项目或标签" aria-label="搜索图" />
        </div>
        <input
          ref="fileInput"
          type="file"
          accept=".excalidraw,application/json"
          class="hidden"
          @change="onFile"
        />
        <Button variant="secondary" size="sm" @click="pickFile">导入 .excalidraw 文件</Button>
      </div>

      <p v-if="fileError" class="text-[12px] text-[#dc2626]" role="alert">{{ fileError }}</p>
      <p v-if="error" class="text-[12px] text-[#dc2626]" role="alert">{{ error }}</p>

      <div
        class="ws-diagram-picker max-h-[52vh] overflow-y-auto rounded-xl border border-black/[0.08] p-1 dark:border-white/10"
      >
        <p v-if="loading" class="px-3 py-6 text-center text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          加载中…
        </p>
        <p
          v-else-if="!filtered.length"
          class="px-3 py-6 text-center text-[12px] text-[#52525b] dark:text-[#a1a1a1]"
        >{{ diagrams.length ? '没有匹配的图' : (props.purpose === 'study' ? '还没有学习图，先在笔记页新建图或导入 .excalidraw 文件' : '还没有图，先导入 .excalidraw 文件或在文档页新建图') }}</p>
        <button
          v-for="diagram in filtered"
          :key="diagram.name"
          type="button"
          class="ws-diagram-picker__item flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left transition-colors hover:bg-black/[0.04] dark:hover:bg-white/[0.06]"
          @click="emit('select', diagram)"
        >
          <span
            class="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-black/[0.04] text-[#52525b] dark:bg-white/[0.06] dark:text-[#a1a1a1]"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <rect x="1.5" y="2.5" width="5" height="4" rx="1" stroke="currentColor" stroke-width="1.3" />
              <rect x="9.5" y="9.5" width="5" height="4" rx="1" stroke="currentColor" stroke-width="1.3" />
              <path d="M6.5 4.5h3v7" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
            </svg>
          </span>
          <span class="min-w-0 flex-1">
            <span class="block truncate text-[13px] font-medium text-[#18181b] dark:text-[#ededed]">
              {{ diagram.title }}
            </span>
            <span class="mt-0.5 block truncate text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
              <template v-if="diagram.project">
                {{ projectTitles.get(diagram.project) || '原项目已删除' }}<template v-if="diagram.module"> / {{ diagram.module }}</template>
              </template>
              <template v-else>未关联项目</template>
              · 更新于 {{ formatDateTime(diagram.updatedAt) }}
            </span>
          </span>
        </button>
      </div>

      <footer class="ws-modal-footer flex justify-end">
        <Button variant="ghost" @click="emit('close')">取消</Button>
      </footer>
    </div>
  </Modal>
</template>
