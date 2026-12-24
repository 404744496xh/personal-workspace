<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Modal from '../../shared/components/ui/Modal.vue'
import Select from '../../shared/components/ui/Select.vue'
import { messageOf } from '../../shared/utils'
import type { Project } from '../projects/types'
import { importSwagger } from './api'
import { resolveEnvironmentUrl, usesEnvironment } from './helpers'
import type { SwaggerImportPayload, SwaggerImportResult } from './types'
import Checkbox from '../../shared/components/ui/Checkbox.vue'

const MAX_FILE_BYTES = 5 * 1024 * 1024

const props = defineProps<{
  projects: Project[]
  defaultProject?: string
}>()

const emit = defineEmits<{
  imported: [result: SwaggerImportResult, project: string]
  close: []
}>()

function initialProject(): string {
  if (props.defaultProject && props.projects.some((item) => item.name === props.defaultProject)) {
    return props.defaultProject
  }
  return props.projects[0]?.name ?? ''
}

function defaultEnvOf(projectName: string): string {
  const project = props.projects.find((item) => item.name === projectName)
  return project?.environments.find((item) => item.url.trim())?.name ?? ''
}

function savedSwaggerUrl(projectName: string): string {
  return props.projects.find((item) => item.name === projectName)?.swaggerUrl?.trim() ?? ''
}

const project = ref(initialProject())
const environments = computed(
  () => props.projects.find((item) => item.name === project.value)?.environments ?? []
)
const environment = ref(defaultEnvOf(project.value))
const mode = ref<'url' | 'file'>('url')
const sourceUrl = ref(savedSwaggerUrl(project.value))
const fileInput = ref<HTMLInputElement | null>(null)
const fileName = ref('')
const fileContent = ref('')
const sync = ref(true)
const busy = ref(false)
const error = ref('')

watch(project, (value) => {
  environment.value = defaultEnvOf(value)
  sourceUrl.value = savedSwaggerUrl(value)
  error.value = ''
})

const selectedEnvUrl = computed(
  () => environments.value.find((item) => item.name === environment.value)?.url ?? ''
)

function onProjectChange(value: string): void {
  project.value = value
}

function pickFile(): void {
  fileInput.value?.click()
}

async function onFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  error.value = ''
  if (file.size > MAX_FILE_BYTES) {
    error.value = 'Swagger 文档超过 5MB 上限'
    fileName.value = ''
    fileContent.value = ''
    return
  }
  try {
    fileContent.value = await file.text()
    fileName.value = file.name
  } catch (err) {
    error.value = `读取文件失败：${messageOf(err)}`
  }
}

function resolveSourceUrl(): string {
  const raw = sourceUrl.value.trim()
  if (!raw) throw new Error('请填写 Swagger 地址或选择 JSON 文件')
  if (!usesEnvironment(raw)) return raw
  return resolveEnvironmentUrl(raw, environments.value, environment.value || null, '请填写 Swagger 地址')
}

async function submit(): Promise<void> {
  if (busy.value) return
  if (!project.value) {
    error.value = '请选择项目'
    return
  }
  let payload: SwaggerImportPayload
  if (mode.value === 'url') {
    try {
      payload = {
        project: project.value,
        sourceUrl: resolveSourceUrl(),
        swaggerUrl: sourceUrl.value.trim(),
        environment: environment.value || null,
        sync: sync.value
      }
    } catch (err) {
      error.value = messageOf(err)
      return
    }
  } else {
    if (!fileContent.value.trim()) {
      error.value = '请选择导出的 Swagger JSON 文件'
      return
    }
    payload = {
      project: project.value,
      content: fileContent.value,
      environment: environment.value || null,
      sync: sync.value
    }
  }
  busy.value = true
  error.value = ''
  try {
    const result = await importSwagger(payload)
    emit('imported', result, project.value)
  } catch (err) {
    error.value = messageOf(err)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal title="导入 / 同步 Swagger" @close="emit('close')">
    <form class="ws-form flex flex-col gap-4" @submit.prevent="submit">
      <p class="text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
        支持 OpenAPI 3.x / Swagger 2.0 的 JSON 文档。导入后按「方法 + 路径」归属到项目，URL 保存为相对路径，由项目环境 URL 拼接；再次导入并勾选同步会更新已有导入接口。
      </p>

      <label class="ws-field flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">项目</span>
        <Select
          :model-value="project"
          aria-label="导入到项目"
          @update:model-value="onProjectChange(String($event))"
        >
          <option v-if="!projects.length" value="">还没有项目</option>
          <option v-for="item in projects" :key="item.name" :value="item.name">{{ item.title }}</option>
        </Select>
      </label>

      <div v-if="environments.length" class="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label class="ws-field flex flex-col gap-1.5">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">使用环境</span>
          <Select v-model="environment" aria-label="Swagger 使用环境">
            <option value="">不指定环境</option>
            <option v-for="item in environments" :key="item.name" :value="item.name">
              {{ item.name }}{{ item.url ? '' : '（未配置 URL）' }}
            </option>
          </Select>
        </label>
        <div class="flex flex-col gap-1.5">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">环境地址</span>
          <span
            class="flex h-9 items-center truncate rounded-lg border border-black/[0.08] bg-black/[0.02] px-3 font-mono text-[12px] text-[#52525b] dark:border-white/10 dark:bg-white/[0.04] dark:text-[#a1a1a1]"
            :title="selectedEnvUrl"
          >{{ selectedEnvUrl || '未配置' }}</span>
        </div>
      </div>

      <div class="ws-field flex flex-col gap-2">
        <div class="flex items-center gap-2">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">Swagger 来源</span>
          <div class="ml-auto flex items-center gap-0.5 rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]">
            <button
              type="button"
              class="h-7 rounded-md px-2.5 text-[11px] font-medium transition-colors"
              :class="mode === 'url'
                ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
              @click="mode = 'url'"
            >地址</button>
            <button
              type="button"
              class="h-7 rounded-md px-2.5 text-[11px] font-medium transition-colors"
              :class="mode === 'file'
                ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
              @click="mode = 'file'"
            >JSON 文件</button>
          </div>
        </div>

        <template v-if="mode === 'url'">
          <Input
            v-model="sourceUrl"
            placeholder="https://dev.example.com/v3/api-docs 或 /v3/api-docs"
            aria-label="Swagger 地址"
            autocomplete="off"
            spellcheck="false"
          />
          <span class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
            以 / 开头或带 baseUrl 变量时按所选环境 URL 拼接；也可直接填写完整地址。拉取时使用所选环境的默认鉴权（开启自动登录会先获取 Token）。
          </span>
        </template>

        <template v-else>
          <input
            ref="fileInput"
            type="file"
            accept=".json,application/json"
            class="hidden"
            @change="onFile"
          />
          <div class="flex items-center gap-2">
            <Button type="button" variant="secondary" size="sm" class="h-9 min-h-9" @click="pickFile">
              选择 JSON 文件
            </Button>
            <span class="min-w-0 truncate text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
              {{ fileName || '未选择文件' }}
            </span>
          </div>
        </template>
      </div>

      <label class="flex items-start gap-2 rounded-[12px] bg-black/[0.03] px-3 py-2 dark:bg-white/[0.04]">
        <Checkbox v-model="sync" class="mt-0.5 h-4 w-4" />
        <span class="flex flex-col">
          <span class="text-[13px] font-medium">同步已有接口</span>
          <span class="text-[11px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
            方法 + 路径相同的已导入接口会更新标题、参数、请求体、文档说明和请求头，文档中已不存在的导入接口会被移除（不影响手动创建的请求）；不勾选则跳过已存在接口且不删除。
          </span>
        </span>
      </label>

      <p
        v-if="error"
        class="ws-form-error rounded-lg bg-[#dc2626]/[0.08] px-3 py-2 text-[12px] text-[#dc2626]"
        role="alert"
      >{{ error }}</p>

      <footer class="ws-modal-footer mt-1 flex justify-end gap-2">
        <Button type="button" variant="ghost" :disabled="busy" @click="emit('close')">取消</Button>
        <Button type="submit" variant="primary" :disabled="busy || !projects.length">
          {{ busy ? '解析导入中…' : (sync ? '导入 / 同步' : '导入') }}
        </Button>
      </footer>
    </form>
  </Modal>
</template>
