<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { lockBodyScroll, unlockBodyScroll } from '../../shared/lib/dialog'
import type { Priority, Recurrence } from '../../shared/types'
import type { Project } from '../projects/types'
import type { Todo, TodoPayload } from './types'
import { projectStatusMeta, projectStatusOf } from '../projects/projectStatus'
import { RECURRENCE_OPTIONS } from './recurrence'
import { formatDateTime } from '../../shared/utils'
import { localDateTimeToIso, toDateTimeLocal } from '../../shared/datetime'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Select from '../../shared/components/ui/Select.vue'
import Textarea from '../../shared/components/ui/Textarea.vue'
import ModuleCombobox from '../../shared/components/ModuleCombobox.vue'

const props = defineProps<{
  todo: Todo | null
  projects: Project[]
  saving: boolean
  defaultProject?: string
  defaultModule?: string
  presetCreatedAt?: string
}>()

const emit = defineEmits<{
  submit: [payload: TodoPayload]
  close: []
}>()

const title = ref(props.todo?.title ?? '')
const detail = ref(props.todo?.detail ?? '')
const priority = ref<Priority>(props.todo?.priority ?? 'MEDIUM')
const project = ref(props.todo?.project ?? props.defaultProject ?? '')
const projectModulesOf = (projectName: string) =>
  props.projects.find((item) => item.name === projectName)?.modules ?? []
const initialModule = props.todo?.module ?? props.defaultModule ?? ''
const module = ref(
  initialModule && projectModulesOf(project.value).includes(initialModule) ? initialModule : '')
const dueDate = ref(props.todo?.dueDate ?? '')
const recurrence = ref<Recurrence>(props.todo?.recurrence ?? 'NONE')
const reporter = ref(props.todo?.reporter ?? '')
const createdAt = ref(toDateTimeLocal(props.todo?.createdAt ?? props.presetCreatedAt)
  || toDateTimeLocal(new Date().toISOString()))
const completed = ref(props.todo?.completed ?? false)
const localError = ref('')

const projectModules = computed(
  () => props.projects.find((item) => item.name === project.value)?.modules ?? []
)
const selectedProjectStatus = computed(() => {
  const found = props.projects.find((item) => item.name === project.value)
  return found ? projectStatusMeta(projectStatusOf(found)) : null
})
const recordedProjectStatus = computed(() => {
  if (!props.todo || props.todo.project !== project.value || !props.todo.projectStatus) return null
  return projectStatusMeta(props.todo.projectStatus)
})
const moduleOptions = computed(() => {
  const options = [...projectModules.value]
  if (module.value && !options.includes(module.value)) {
    options.push(module.value)
  }
  return options
})

watch(project, () => {
  if (module.value && !projectModules.value.includes(module.value)) {
    module.value = ''
  }
})

watch(dueDate, (value) => {
  if (!value) recurrence.value = 'NONE'
})

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && !props.saving) {
    emit('close')
  }
}

function close(): void {
  if (!props.saving) emit('close')
}

function submit(): void {
  const titleValue = title.value.trim()
  if (!titleValue) {
    localError.value = '请输入标题'
    return
  }
  if (titleValue.length > 200) {
    localError.value = '标题不能超过 200 个字符'
    return
  }
  if (dueDate.value && !/^\d{4}-\d{2}-\d{2}$/.test(dueDate.value)) {
    localError.value = '截止日期格式应为 YYYY-MM-DD'
    return
  }
  const createdAtIso = localDateTimeToIso(createdAt.value)
  if (!createdAtIso) {
    localError.value = '请选择有效的创建时间'
    return
  }
  localError.value = ''
  emit('submit', {
    title: titleValue,
    detail: detail.value,
    priority: priority.value,
    project: project.value || null,
    module: module.value || null,
    reporter: reporter.value.trim(),
    dueDate: dueDate.value || null,
    completed: completed.value,
    recurrence: recurrence.value,
    createdAt: createdAtIso
  })
}

let previousFocus: HTMLElement | null = null

onMounted(() => {
  previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
  lockBodyScroll()
  document.addEventListener('keydown', onKeydown)
})
onUnmounted(() => {
  document.removeEventListener('keydown', onKeydown)
  unlockBodyScroll()
  if (previousFocus?.isConnected) previousFocus.focus()
})
</script>

<template>
  <div
    class="ws-modal-overlay fixed inset-0 z-[1000] flex items-center justify-center bg-black/40 p-4 sm:p-6"
    @mousedown.self="close"
  >
    <div
      class="ws-modal max-h-[calc(100dvh-2rem)] w-full max-w-[520px] overflow-y-auto rounded-xl border border-black/[0.10] bg-white p-6 shadow-[0_16px_48px_rgba(0,0,0,0.12)] dark:border-white/10 dark:bg-[#111111]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="ws-todo-form-title"
    >
      <header class="ws-modal-header mb-5 flex items-center justify-between">
        <h2 id="ws-todo-form-title" class="text-[17px] font-semibold tracking-[-0.01em]">
          {{ todo ? '编辑待办' : '新建待办' }}
        </h2>
        <Button variant="ghost" size="sm" :disabled="saving" @click="close">关闭</Button>
      </header>

      <form class="ws-form flex flex-col gap-4" @submit.prevent="submit">
        <label class="ws-field flex flex-col gap-1.5">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">标题</span>
          <Input
            v-model="title"
            autofocus
            maxlength="200"
            autocomplete="off"
            placeholder="要做什么"
          />
        </label>

        <label class="ws-field flex flex-col gap-1.5">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">详情</span>
          <Textarea
            v-model="detail"
            maxlength="5000"
            rows="4"
            placeholder="补充说明、验收标准或上下文"
          ></Textarea>
        </label>

        <div class="ws-field-row grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label class="ws-field flex min-w-0 flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">项目</span>
            <Select v-model="project" class="w-full">
              <option value="">未分类</option>
              <option v-for="item in projects" :key="item.name" :value="item.name">
                {{ item.title }}
              </option>
            </Select>
          </label>
          <label class="ws-field flex min-w-0 flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">标签</span>
            <ModuleCombobox
              v-model="module"
              :options="moduleOptions"
              :disabled="!project"
              aria-label="标签"
              placeholder="未分标签，可直接输入新标签"
            />
          </label>
        </div>
        <p class="ws-hint -mt-1 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          标签可直接输入新标签，保存后自动加入项目。<template v-if="recordedProjectStatus">该待办记录的项目状态为「{{ recordedProjectStatus.label }}」<template v-if="selectedProjectStatus && selectedProjectStatus.value !== recordedProjectStatus.value">，项目当前为「{{ selectedProjectStatus.label }}」</template>。</template><template v-else-if="selectedProjectStatus">项目当前状态「{{ selectedProjectStatus.label }}」会随待办一起记录。</template>
        </p>

        <div class="ws-field-row grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label class="ws-field flex min-w-0 flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">优先级</span>
            <Select v-model="priority" class="w-full">
              <option value="HIGH">高</option>
              <option value="MEDIUM">中</option>
              <option value="LOW">低</option>
            </Select>
          </label>
          <label class="ws-field flex min-w-0 flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">截止日期</span>
            <input
              v-model="dueDate"
              class="h-9 w-full rounded-lg border border-black/[0.08] bg-white px-3 text-[14px] text-[#18181b] outline-none transition-[border-color,box-shadow,background-color] duration-200 ease-[var(--ws-ease)] focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:[color-scheme:dark]"
              type="date"
            />
          </label>
        </div>

        <div class="ws-field flex min-w-0 flex-col gap-1.5">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">重复</span>
          <div
            class="inline-flex w-fit max-w-full flex-wrap gap-0.5 rounded-xl bg-black/[0.04] p-0.5 dark:bg-white/[0.06]"
            role="group"
            aria-label="重复规则"
          >
            <button
              v-for="option in RECURRENCE_OPTIONS"
              :key="option.value"
              type="button"
              class="min-h-9 rounded-[10px] px-3 text-[12px] font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 disabled:cursor-not-allowed disabled:opacity-35"
              :class="recurrence === option.value
                ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
              :disabled="!dueDate && option.value !== 'NONE'"
              :aria-pressed="recurrence === option.value"
              @click="recurrence = option.value"
            >{{ option.label }}</button>
          </div>
          <p v-if="!dueDate" class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
            设置截止日期后才能重复
          </p>
        </div>

        <div class="ws-field-row grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label class="ws-field flex min-w-0 flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">姓名</span>
            <Input
              v-model.trim="reporter"
              maxlength="64"
              autocomplete="off"
              placeholder="提出人姓名，例如 张三"
            />
          </label>
          <label class="ws-field flex min-w-0 flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">创建时间</span>
            <input
              v-model="createdAt"
              class="ws-created-input h-9 w-full rounded-lg border border-black/[0.08] bg-white px-3 text-[14px] text-[#18181b] outline-none transition-[border-color,box-shadow,background-color] duration-200 ease-[var(--ws-ease)] focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:[color-scheme:dark]"
              type="datetime-local"
            />
          </label>
        </div>

        <label
          class="ws-check-row flex min-h-11 items-center gap-3 text-[13px] text-[#52525b] dark:text-[#a1a1a1]"
        >
          <input v-model="completed" type="checkbox" class="ws-check h-5 w-5 accent-[#18181b]" />
          <span>已完成</span>
          <span v-if="todo?.completedAt" class="ml-auto text-[12px] tabular-nums">
            完成于 {{ formatDateTime(todo.completedAt) }}
          </span>
        </label>

        <p
          v-if="localError"
          class="ws-form-error rounded-lg bg-[#dc2626]/[0.08] px-3 py-2 text-[12px] text-[#dc2626]"
          role="alert"
        >{{ localError }}</p>

        <footer class="ws-modal-footer mt-1 flex justify-end gap-2">
          <Button type="button" variant="ghost" :disabled="saving" @click="close">取消</Button>
          <Button type="submit" variant="primary" :disabled="saving">
            {{ saving ? '保存中…' : '保存' }}
          </Button>
        </footer>
      </form>
    </div>
  </div>
</template>
