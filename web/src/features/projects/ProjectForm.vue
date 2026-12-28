<script setup lang="ts">
import { ref, watch } from 'vue'
import type {
  EnvironmentAuthConfig,
  EnvironmentAutoLoginConfig,
  Project,
  ProjectEnvironment,
  ProjectPayload,
  ProjectRepo
} from './types'
import { isStandalone } from '../../shared/platform'
import { REPO_PLATFORMS, detectPlatform } from './repoPlatform'
import { DEFAULT_PROJECT_STATUS, PROJECT_STATUSES, projectStatusMeta, projectStatusOf } from './projectStatus'
import type { ProjectStatus } from './projectStatus'
import { formatDate, todayString } from '../../shared/utils'
import Modal from '../../shared/components/ui/Modal.vue'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Select from '../../shared/components/ui/Select.vue'
import DateInput from '../../shared/components/ui/DateInput.vue'
import Textarea from '../../shared/components/ui/Textarea.vue'
import ModuleEditor from '../../shared/components/ModuleEditor.vue'
import Checkbox from '../../shared/components/ui/Checkbox.vue'

const props = defineProps<{
  project: Project | null
  saving: boolean
}>()

const emit = defineEmits<{
  save: [payload: ProjectPayload]
  renamed: [from: string, to: string]
  close: []
}>()

interface RepoDraft {
  id: string
  name: string
  platform: ProjectRepo['platform'] & string
  url: string
  branch: string
  localPath: string
}

const standalone = isStandalone()
const repos = ref<RepoDraft[]>(
  (props.project?.repos ?? []).map((repo) => ({
    id: repo.id,
    name: repo.name ?? '',
    platform: (repo.platform ?? 'other') as RepoDraft['platform'],
    url: repo.url ?? '',
    branch: repo.branch ?? '',
    localPath: repo.localPath ?? ''
  }))
)
let repoSeq = 0

function newRepoId(): string {
  repoSeq += 1
  return `repo-${Date.now().toString(36)}-${repoSeq}`
}

function addRepo(): void {
  if (repos.value.length >= 10) return
  repos.value.push({
    id: newRepoId(),
    name: '',
    platform: 'other',
    url: '',
    branch: '',
    localPath: ''
  })
}

function removeRepo(index: number): void {
  repos.value.splice(index, 1)
}

function repoNameFromUrl(url: string): string {
  const cleaned = url.trim().replace(/\.git$/i, '')
  const part = cleaned.split(/[/:]/).filter(Boolean).pop() ?? ''
  return part.slice(0, 50)
}

function onRepoUrl(repo: RepoDraft): void {
  if (!repo.url.trim()) return
  const detected = detectPlatform(repo.url)
  if (detected !== 'other' || !repo.platform) {
    repo.platform = detected
  }
  if (!repo.name.trim()) {
    repo.name = repoNameFromUrl(repo.url)
  }
}

interface TimelineRow {
  key: string
  status: ProjectStatus
  date: string
  startedAt: string | null
  pending: boolean
}

let timelineSeq = 0

function newTimelineRow(status: ProjectStatus, date: string,
  startedAt: string | null = null, pending = false): TimelineRow {
  timelineSeq += 1
  return { key: `timeline-${timelineSeq}`, status, date, startedAt, pending }
}

function toTimeline(project: Project | null): TimelineRow[] {
  if (!project) return []
  const changes = (project.statusHistory ?? []).filter((change) => change?.status)
  if (!changes.length) {
    return [newTimelineRow(projectStatusOf(project), todayString())]
  }
  return changes.map((change) => newTimelineRow(
    change.status,
    formatDate(change.startedAt) || todayString(),
    change.startedAt
  ))
}

const title = ref(props.project?.title ?? '')
const modules = ref<string[]>(props.project ? [...props.project.modules] : [])
const tags = ref<string[]>(props.project ? [...props.project.tags] : [])
const PROJECT_TAG_PRESETS = ['工作', '学习', '个人']
const status = ref<ProjectStatus>(
  props.project ? projectStatusOf(props.project) : DEFAULT_PROJECT_STATUS)
const timeline = ref<TimelineRow[]>(toTimeline(props.project))
const note = ref(props.project?.note ?? '')
const DEFAULT_ENVIRONMENTS: ProjectEnvironment[] = [
  { name: '开发环境', url: '' },
  { name: '测试环境', url: '' },
  { name: '生产环境', url: '' }
]
interface EnvironmentVariableDraft {
  key: string
  value: string
}
const ENV_AUTH_TYPES: { value: EnvironmentAuthConfig['type']; label: string }[] = [
  { value: 'none', label: '无' },
  { value: 'bearer', label: 'Bearer Token' },
  { value: 'basic', label: 'Basic Auth' },
  { value: 'apiKey', label: 'API Key' }
]
function envAuthLabel(type: EnvironmentAuthConfig['type']): string {
  return ENV_AUTH_TYPES.find((item) => item.value === type)?.label ?? '无'
}
function varHint(key: string): string {
  return `{{${key}}}`
}
function defaultAutoLogin(): EnvironmentAutoLoginConfig {
  return {
    enabled: false,
    loginUrl: '',
    loginBody: '{"username":"{{username}}","password":"{{password}}"}',
    tokenPath: 'access',
    refreshUrl: '',
    refreshBody: '{"refresh":"{{refreshToken}}"}',
    refreshTokenPath: 'refresh'
  }
}
function copyEnvironmentAuth(auth?: EnvironmentAuthConfig | null): EnvironmentAuthConfig {
  const type = auth?.type
  return {
    type: type === 'bearer' || type === 'basic' || type === 'apiKey' ? type : 'none',
    token: auth?.token ?? '',
    username: auth?.username ?? '',
    password: auth?.password ?? '',
    key: auth?.key ?? '',
    value: auth?.value ?? '',
    location: auth?.location === 'query' ? 'query' : 'header',
    autoLogin: auth?.autoLogin
      ? {
          enabled: auth.autoLogin.enabled === true,
          loginUrl: auth.autoLogin.loginUrl ?? '',
          loginBody: auth.autoLogin.loginBody ?? '',
          tokenPath: auth.autoLogin.tokenPath ?? 'access',
          refreshUrl: auth.autoLogin.refreshUrl ?? '',
          refreshBody: auth.autoLogin.refreshBody ?? '{"refresh":"{{refreshToken}}"}',
          refreshTokenPath: auth.autoLogin.refreshTokenPath ?? 'refresh'
        }
      : null
  }
}
interface EnvironmentAuthDraft extends Omit<EnvironmentAuthConfig, 'autoLogin'> {
  autoLogin: EnvironmentAutoLoginConfig
}
function toAuthDraft(auth?: EnvironmentAuthConfig | null): EnvironmentAuthDraft {
  const copied = copyEnvironmentAuth(auth)
  return { ...copied, autoLogin: copied.autoLogin ?? defaultAutoLogin() }
}
function cleanEnvironmentAuth(auth: EnvironmentAuthDraft): EnvironmentAuthConfig {
  const auto = auth.autoLogin
  return {
    type: auth.type,
    token: auth.token.trim(),
    username: auth.username.trim(),
    password: auth.password.trim(),
    key: auth.key.trim(),
    value: auth.value.trim(),
    location: auth.location,
    autoLogin: auth.type === 'bearer' && auto.enabled
      ? {
          enabled: true,
          loginUrl: auto.loginUrl.trim(),
          loginBody: auto.loginBody.trim(),
          tokenPath: auto.tokenPath.trim() || 'access',
          refreshUrl: auto.refreshUrl.trim(),
          refreshBody: auto.refreshBody.trim(),
          refreshTokenPath: auto.refreshTokenPath.trim() || 'refresh'
        }
      : null
  }
}
interface EnvironmentDraft {
  key: string
  name: string
  url: string
  variables: EnvironmentVariableDraft[]
  auth: EnvironmentAuthDraft
}
let environmentSeq = 0
function newEnvironmentKey(): string {
  environmentSeq += 1
  return `env-${environmentSeq}`
}
const expandedEnvironments = ref<string[]>([])
function toggleEnvironment(key: string): void {
  expandedEnvironments.value = expandedEnvironments.value.includes(key)
    ? expandedEnvironments.value.filter((item) => item !== key)
    : [...expandedEnvironments.value, key]
}
const expandedEnvAuth = ref<string[]>([])
function toggleEnvironmentAuth(key: string): void {
  expandedEnvAuth.value = expandedEnvAuth.value.includes(key)
    ? expandedEnvAuth.value.filter((item) => item !== key)
    : [...expandedEnvAuth.value, key]
}
const environments = ref<EnvironmentDraft[]>(
  (props.project ? (props.project.environments ?? DEFAULT_ENVIRONMENTS) : DEFAULT_ENVIRONMENTS)
    .map((item) => ({
      key: newEnvironmentKey(),
      name: item.name,
      url: item.url,
      variables: (item.variables ?? []).map((variable) => ({
        key: variable.key,
        value: variable.value
      })),
      auth: toAuthDraft(item.auth)
    }))
)
function addEnvironment(): void {
  if (environments.value.length >= 10) return
  const draft: EnvironmentDraft = {
    key: newEnvironmentKey(),
    name: '',
    url: '',
    variables: [],
    auth: toAuthDraft(null)
  }
  environments.value.push(draft)
  expandedEnvironments.value = [...expandedEnvironments.value, draft.key]
}
function removeEnvironment(index: number): void {
  environments.value.splice(index, 1)
}
function addEnvironmentVariable(item: EnvironmentDraft): void {
  if (item.variables.length >= 50) return
  item.variables.push({ key: '', value: '' })
}
function removeEnvironmentVariable(item: EnvironmentDraft, index: number): void {
  item.variables.splice(index, 1)
}
const swaggerUrl = ref(props.project?.swaggerUrl ?? '')
const editor = ref<InstanceType<typeof ModuleEditor> | null>(null)
const tagsEditor = ref<InstanceType<typeof ModuleEditor> | null>(null)
const localError = ref('')

watch(status, (next) => {
  if (!props.project || !timeline.value.length) return
  const rows = timeline.value
  const last = rows[rows.length - 1]
  if (last.pending) {
    const previous = rows[rows.length - 2]
    if (previous && previous.status === next) rows.pop()
    else last.status = next
    return
  }
  if (next !== last.status) {
    const today = todayString()
    rows.push(newTimelineRow(next, last.date > today ? last.date : today, null, true))
  }
})

function addStage(): void {
  const rows = timeline.value
  if (!rows.length) return
  const last = rows[rows.length - 1]
  const previous = rows[rows.length - 2]
  const fallback = PROJECT_STATUSES.map((item) => item.value)
    .find((value) => value !== previous?.status && value !== last.status) ?? last.status
  rows.splice(rows.length - 1, 0, newTimelineRow(fallback, last.date))
}

function removeStage(index: number): void {
  const rows = timeline.value
  if (index < 0 || index >= rows.length || rows.length <= 1) return
  const removingCurrent = index === rows.length - 1
  rows.splice(index, 1)
  if (removingCurrent) status.value = rows[rows.length - 1].status
}

function startedAtOf(row: TimelineRow): string {
  if (row.startedAt && formatDate(row.startedAt) === row.date) return row.startedAt
  return new Date(`${row.date}T12:00:00`).toISOString()
}

function timelineError(): string {
  const rows = timeline.value
  if (!rows.length) return '状态时间线至少保留一段'
  if (rows[rows.length - 1].status !== status.value) return '当前状态与时间线最后一段不一致'
  for (let index = 0; index < rows.length; index += 1) {
    if (!rows[index].date) return '请填写每段状态的开始日期'
    if (index === 0) continue
    if (rows[index].status === rows[index - 1].status) return '相邻阶段状态不能相同'
    if (rows[index].date < rows[index - 1].date) return '状态时间线日期需按顺序排列'
  }
  return ''
}

function close(): void {
  if (!props.saving) emit('close')
}

function onModuleRename(from: string, to: string): void {
  if (props.project) emit('renamed', from, to)
}

function submit(): void {
  if (!(editor.value?.commit() ?? true)) return
  if (!(tagsEditor.value?.commit() ?? true)) return
  const titleValue = title.value.trim()
  if (!titleValue) {
    localError.value = '请输入项目名称'
    return
  }
  const environmentPayload: ProjectEnvironment[] = environments.value
    .map((item) => ({
      name: item.name.trim(),
      url: item.url.trim(),
      variables: item.variables
        .map((variable) => ({ key: variable.key.trim(), value: variable.value.trim() }))
        .filter((variable) => variable.key || variable.value),
      auth: cleanEnvironmentAuth(item.auth)
    }))
    .filter((item) => item.name || item.url)
  if (environmentPayload.length > 10) {
    localError.value = '环境最多 10 个'
    return
  }
  if (environmentPayload.some((item) => !item.name)) {
    localError.value = '环境名称不能为空'
    return
  }
  if (new Set(environmentPayload.map((item) => item.name)).size !== environmentPayload.length) {
    localError.value = '环境名称不能重复'
    return
  }
  if (environmentPayload.some((item) => item.name.length > 32)) {
    localError.value = '环境名称不能超过 32 个字符'
    return
  }
  if (environmentPayload.some((item) => item.url.length > 2000)) {
    localError.value = '环境 URL 不能超过 2000 个字符'
    return
  }
  if (environmentPayload.some((item) => item.url && !/^https?:\/\//i.test(item.url))) {
    localError.value = '环境 URL 需以 http:// 或 https:// 开头'
    return
  }
  for (const item of environmentPayload) {
    if ((item.variables ?? []).length > 50) {
      localError.value = `环境「${item.name}」变量最多 50 个`
      return
    }
    if ((item.variables ?? []).some((variable) => !variable.key)) {
      localError.value = `环境「${item.name}」变量名不能为空`
      return
    }
    if (new Set((item.variables ?? []).map((variable) => variable.key)).size
      !== (item.variables ?? []).length) {
      localError.value = `环境「${item.name}」变量名不能重复`
      return
    }
    if ((item.variables ?? []).some((variable) => variable.key.length > 64)) {
      localError.value = '环境变量名不能超过 64 个字符'
      return
    }
    if ((item.variables ?? []).some((variable) => variable.value.length > 2000)) {
      localError.value = '环境变量值不能超过 2000 个字符'
      return
    }
    const auto = item.auth?.type === 'bearer' ? item.auth.autoLogin : null
    if (auto?.enabled) {
      if (!auto.loginUrl) {
        localError.value = `环境「${item.name}」启用自动获取 Token 后需填写登录地址`
        return
      }
      if (!/^(\/|https?:\/\/)/i.test(auto.loginUrl)) {
        localError.value = '自动获取 Token 的登录地址需以 / 或 http:// / https:// 开头'
        return
      }
      if (auto.refreshUrl && !/^(\/|https?:\/\/)/i.test(auto.refreshUrl)) {
        localError.value = '刷新 Token 的地址需以 / 或 http:// / https:// 开头'
        return
      }
      if (auto.loginUrl.length > 4096 || auto.refreshUrl.length > 4096) {
        localError.value = '自动获取 Token 的地址不能超过 4096 个字符'
        return
      }
      if (auto.loginBody.length > 20_000 || auto.refreshBody.length > 20_000) {
        localError.value = '自动获取 Token 的请求体不能超过 20000 个字符'
        return
      }
    }
  }
  if (props.project) {
    const error = timelineError()
    if (error) {
      localError.value = error
      return
    }
  }
  const swaggerUrlValue = swaggerUrl.value.trim()
  if (swaggerUrlValue.length > 2048) {
    localError.value = 'Swagger 同步地址不能超过 2048 个字符'
    return
  }
  if (
    swaggerUrlValue
    && !/^(\/|https?:\/\/)/i.test(swaggerUrlValue)
    && !swaggerUrlValue.includes('{{')
  ) {
    localError.value = 'Swagger 同步地址需以 / 或 http:// / https:// 开头'
    return
  }
  const repoPayload: ProjectRepo[] = repos.value
    .map((repo) => ({
      id: repo.id,
      name: (repo.name.trim() || repoNameFromUrl(repo.url)).slice(0, 50),
      platform: repo.platform,
      url: repo.url.trim() || null,
      branch: repo.branch.trim() || null,
      ...(standalone ? { localPath: repo.localPath.trim() || null } : {})
    }))
    .filter((repo) => repo.name || repo.url || repo.localPath)
  if (repoPayload.length > 10) {
    localError.value = '代码仓库最多 10 个'
    return
  }
  if (repoPayload.some((repo) => (repo.url ?? '').length > 500)) {
    localError.value = '仓库地址不能超过 500 个字符'
    return
  }
  if (repoPayload.some((repo) => (repo.branch ?? '').length > 100)) {
    localError.value = '分支名不能超过 100 个字符'
    return
  }
  if (repoPayload.some((repo) => (repo.localPath ?? '').length > 500)) {
    localError.value = '本地文件夹不能超过 500 个字符'
    return
  }
  localError.value = ''
  const payload: ProjectPayload = {
    title: titleValue,
    modules: [...modules.value],
    status: status.value,
    note: note.value.trim(),
    environments: environmentPayload,
    swaggerUrl: swaggerUrlValue,
    repos: repoPayload,
    tags: [...tags.value]
  }
  if (props.project) {
    payload.statusHistory = timeline.value.map((row) => ({
      status: row.status,
      startedAt: startedAtOf(row)
    }))
  }
  emit('save', payload)
}
</script>

<template>
  <Modal :title="project ? '编辑项目' : '新建项目'" @close="close">
    <form class="ws-form flex flex-col gap-4" @submit.prevent="submit">
      <label class="ws-field flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">项目名称</span>
        <Input v-model="title" autofocus maxlength="200" autocomplete="off" placeholder="如：个人工作台" />
      </label>

      <div class="ws-field flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">模块标签</span>
        <ModuleEditor ref="editor" v-model="modules" @rename="onModuleRename" />
        <span class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">用于待办、文档、图的归类</span>
      </div>

      <div class="ws-field flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">项目标签</span>
        <ModuleEditor
          ref="tagsEditor"
          v-model="tags"
          :max="10"
          :presets="PROJECT_TAG_PRESETS"
        />
        <span class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">如 工作 / 学习 / 个人；只有带「工作」标签的项目才会进入周报 / 月报 / 年终总结，已归档项目自动排除</span>
      </div>

      <label class="ws-field flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">状态</span>
        <Select v-model="status" class="ws-project-status">
          <option v-for="item in PROJECT_STATUSES" :key="item.value" :value="item.value">
            {{ item.label }}
          </option>
        </Select>
        <span class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">切换状态会追加一段；误操作可在下方时间线删除。</span>
      </label>

      <div v-if="project" class="ws-field flex flex-col gap-1.5">
        <div class="flex items-center justify-between gap-2">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">状态时间线</span>
          <button
            type="button"
            class="ws-timeline-add inline-flex min-h-8 items-center gap-1 rounded-full px-2 text-[12px] font-medium text-[#18181b] transition-colors hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#18181b]/20 dark:text-[#ededed] dark:hover:bg-[#ededed]/[0.14]"
            @click="addStage"
          >
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
            </svg>
            添加阶段
          </button>
        </div>
        <ol
          class="ws-timeline-editor max-h-52 space-y-1.5 overflow-y-auto rounded-[12px] border border-black/[0.05] bg-black/[0.02] p-2 dark:border-white/[0.06] dark:bg-white/[0.025]"
        >
          <li
            v-for="(row, index) in timeline"
            :key="row.key"
            class="ws-timeline-row flex items-center gap-1.5"
          >
            <span
              v-if="index === timeline.length - 1"
              class="ws-timeline-current inline-flex h-11 w-[104px] shrink-0 items-center gap-1.5 rounded-full px-3 text-[13px]"
              :class="projectStatusMeta(row.status).badge"
              title="当前状态，请在上方切换"
            >
              <i
                class="h-1.5 w-1.5 shrink-0 rounded-full"
                :class="projectStatusMeta(row.status).dot"
                aria-hidden="true"
              ></i>
              <span class="truncate">{{ projectStatusMeta(row.status).label }}</span>
            </span>
            <Select
              v-else
              v-model="row.status"
              class="w-[104px] shrink-0"
              :aria-label="`第 ${index + 1} 段状态`"
            >
              <option v-for="item in PROJECT_STATUSES" :key="item.value" :value="item.value">
                {{ item.label }}
              </option>
            </Select>
            <DateInput
              v-model="row.date"
              class="min-w-0 flex-1"
              :aria-label="`第 ${index + 1} 段开始日期`"
            />
            <Button
              v-if="timeline.length > 1"
              type="button"
              variant="ghost"
              size="icon"
              class="ws-timeline-remove shrink-0 text-[#dc2626]/75 hover:text-[#dc2626]"
              :aria-label="index === timeline.length - 1
                ? '删除当前阶段并回退到上一阶段'
                : `删除第 ${index + 1} 段`"
              :title="index === timeline.length - 1
                ? '删除当前阶段并回退到上一阶段'
                : '删除该阶段'"
              @click="removeStage(index)"
            >
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path
                  d="M2.5 4.5h11M6.5 4.5V3h3v1.5M4 4.5l.6 8.5h6.8l.6-8.5"
                  stroke="currentColor"
                  stroke-width="1.4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </Button>
          </li>
        </ol>
        <span class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          调整每段开始日期或删除误操作阶段；删除最后一段会回退到上一阶段，切换状态会追加新阶段。
        </span>
      </div>

      <label class="ws-field flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">备注</span>
        <Textarea v-model="note" maxlength="2000" rows="3" placeholder="项目目标、当前阶段或风险"></Textarea>
      </label>

      <div class="ws-field flex flex-col gap-2">
        <div class="flex items-center justify-between">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">环境 URL</span>
          <button
            type="button"
            class="rounded-lg px-2 py-1 text-[12px] font-medium text-[#18181b] transition-colors hover:bg-black/[0.05] disabled:opacity-40 dark:text-[#ededed] dark:hover:bg-white/[0.08]"
            :disabled="environments.length >= 10"
            @click="addEnvironment"
          >添加环境</button>
        </div>
        <p v-if="!environments.length" class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          还没有环境 URL，可添加开发 / 测试 / 生产环境地址，供 API 调试和 Swagger 同步拼接相对路径。
        </p>
        <div
          v-for="(item, index) in environments"
          :key="item.key"
          class="ws-project-env flex flex-col gap-2 rounded-[12px] border border-black/[0.06] p-2 dark:border-white/[0.08]"
        >
          <div class="flex items-center gap-2">
            <Input
              v-model="item.name"
              maxlength="32"
              class="w-[116px] shrink-0"
              placeholder="环境名"
              :aria-label="`环境 ${index + 1} 名称`"
            />
            <Input
              v-model="item.url"
              maxlength="2000"
              class="min-w-0 flex-1"
              placeholder="https://dev.example.com"
              :aria-label="`${item.name || '环境'} URL`"
            />
            <button
              type="button"
              class="shrink-0 rounded-lg px-2 py-1.5 text-[12px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.05] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
              :title="`${item.name || '环境'} 的变量`"
              @click="toggleEnvironment(item.key)"
            >变量{{ item.variables.length ? ` ${item.variables.length}` : '' }}</button>
            <button
              type="button"
              class="shrink-0 rounded-lg px-2 py-1.5 text-[12px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.05] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
              :title="`${item.name || '环境'} 的默认鉴权`"
              @click="toggleEnvironmentAuth(item.key)"
            >鉴权{{ item.auth.type === 'none' ? '' : ` · ${envAuthLabel(item.auth.type)}` }}</button>
            <button
              type="button"
              class="shrink-0 rounded-lg px-2 py-1.5 text-[12px] text-[#dc2626] transition-colors hover:bg-[#dc2626]/[0.08]"
              @click="removeEnvironment(index)"
            >删除</button>
          </div>
          <div
            v-if="expandedEnvironments.includes(item.key)"
            class="ws-project-env-vars flex flex-col gap-1.5 border-t border-black/[0.06] pt-2 dark:border-white/[0.08]"
          >
            <div class="flex items-center justify-between">
              <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
                环境变量：请求中用双花括号引用变量名，baseUrl 自动等于环境 URL
              </span>
              <button
                type="button"
                class="rounded-lg px-2 py-1 text-[11px] font-medium text-[#18181b] transition-colors hover:bg-black/[0.05] disabled:opacity-40 dark:text-[#ededed] dark:hover:bg-white/[0.08]"
                :disabled="item.variables.length >= 50"
                @click="addEnvironmentVariable(item)"
              >添加变量</button>
            </div>
            <p v-if="!item.variables.length" class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
              还没有变量，例如 token、tenantId、appId。
            </p>
            <div
              v-for="(variable, variableIndex) in item.variables"
              :key="variableIndex"
              class="flex items-center gap-1.5"
            >
              <Input
                v-model="variable.key"
                maxlength="64"
                class="w-[130px] shrink-0"
                placeholder="变量名"
                :aria-label="`环境变量 ${variableIndex + 1} 名称`"
              />
              <Input
                v-model="variable.value"
                maxlength="2000"
                class="min-w-0 flex-1"
                placeholder="变量值"
                :aria-label="`环境变量 ${variableIndex + 1} 值`"
              />
              <button
                type="button"
                class="shrink-0 rounded-lg px-2 py-1.5 text-[12px] text-[#dc2626] transition-colors hover:bg-[#dc2626]/[0.08]"
                @click="removeEnvironmentVariable(item, variableIndex)"
              >删除</button>
            </div>
          </div>
          <div
            v-if="expandedEnvAuth.includes(item.key)"
            class="ws-project-env-auth flex flex-col gap-2 border-t border-black/[0.06] pt-2 dark:border-white/[0.08]"
          >
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">环境默认鉴权</span>
              <Select
                v-model="item.auth.type"
                class="w-[145px]"
                :aria-label="`${item.name || '环境'} 的鉴权方式`"
              >
                <option v-for="option in ENV_AUTH_TYPES" :key="option.value" :value="option.value">
                  {{ option.label }}
                </option>
              </Select>
              <span class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                API 请求认证选「跟随环境」时生效；值支持 {{ varHint('变量') }} 引用
              </span>
            </div>

            <template v-if="item.auth.type === 'bearer'">
              <label class="flex items-center gap-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
                <Checkbox
                  v-model="item.auth.autoLogin.enabled"
                  class="h-4 w-4"
                 />
                <span>自动获取 / 刷新 Token（Token 过期自动登录）</span>
              </label>
              <div v-if="!item.auth.autoLogin.enabled" class="grid gap-1">
                <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">Bearer Token</span>
                <Input
                  v-model="item.auth.token"
                  maxlength="4000"
                  placeholder="Token 或 {{token}}"
                  :aria-label="`${item.name || '环境'} 的默认 Bearer Token`"
                  autocomplete="off"
                  spellcheck="false"
                />
              </div>
              <div v-else class="grid gap-2">
                <div class="grid grid-cols-[minmax(0,1fr)_150px] gap-2">
                  <div class="grid gap-1">
                    <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">登录地址</span>
                    <Input
                      v-model="item.auth.autoLogin.loginUrl"
                      maxlength="4096"
                      placeholder="/api/users/login/"
                      :aria-label="`${item.name || '环境'} 的自动登录地址`"
                      autocomplete="off"
                      spellcheck="false"
                    />
                  </div>
                  <div class="grid gap-1">
                    <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">Token 字段路径</span>
                    <Input
                      v-model="item.auth.autoLogin.tokenPath"
                      maxlength="200"
                      placeholder="access"
                      :aria-label="`${item.name || '环境'} 的 Token 字段路径`"
                      autocomplete="off"
                      spellcheck="false"
                    />
                  </div>
                </div>
                <div class="grid gap-1">
                  <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">登录请求体（JSON）</span>
                  <Textarea
                    v-model="item.auth.autoLogin.loginBody"
                    maxlength="20000"
                    rows="2"
                    class="font-mono text-[12px]"
                    placeholder='{"username":"{{username}}","password":"{{password}}"}'
                    :aria-label="`${item.name || '环境'} 的登录请求体`"
                    spellcheck="false"
                  />
                </div>
                <div class="grid grid-cols-[minmax(0,1fr)_150px] gap-2">
                  <div class="grid gap-1">
                    <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">刷新地址（可选）</span>
                    <Input
                      v-model="item.auth.autoLogin.refreshUrl"
                      maxlength="4096"
                      placeholder="/api/token/refresh/"
                      :aria-label="`${item.name || '环境'} 的刷新地址`"
                      autocomplete="off"
                      spellcheck="false"
                    />
                  </div>
                  <div class="grid gap-1">
                    <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">Refresh 字段路径</span>
                    <Input
                      v-model="item.auth.autoLogin.refreshTokenPath"
                      maxlength="200"
                      placeholder="refresh"
                      :aria-label="`${item.name || '环境'} 的 Refresh 字段路径`"
                      autocomplete="off"
                      spellcheck="false"
                    />
                  </div>
                </div>
                <div class="grid gap-1">
                  <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">刷新请求体（JSON，可用 refreshToken 变量）</span>
                  <Textarea
                    v-model="item.auth.autoLogin.refreshBody"
                    maxlength="20000"
                    rows="2"
                    class="font-mono text-[12px]"
                    placeholder='{"refresh":"{{refreshToken}}"}'
                    :aria-label="`${item.name || '环境'} 的刷新请求体`"
                    spellcheck="false"
                  />
                </div>
                <p class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                  登录 / 刷新地址可写相对路径（按环境 URL 拼接），请求体里可用环境变量如 {{ varHint('username') }}、{{ varHint('password') }}；Token 自动缓存在当前浏览器，刷新失败会重新登录。
                </p>
              </div>
            </template>

            <div v-else-if="item.auth.type === 'basic'" class="grid grid-cols-2 gap-2">
              <div class="grid gap-1">
                <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">用户名</span>
                <Input
                  v-model="item.auth.username"
                  maxlength="256"
                  placeholder="用户名或 {{username}}"
                  :aria-label="`${item.name || '环境'} 的 Basic 用户名`"
                  autocomplete="off"
                  spellcheck="false"
                />
              </div>
              <div class="grid gap-1">
                <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">密码</span>
                <Input
                  v-model="item.auth.password"
                  type="password"
                  maxlength="512"
                  placeholder="密码或 {{password}}"
                  :aria-label="`${item.name || '环境'} 的 Basic 密码`"
                  autocomplete="new-password"
                />
              </div>
            </div>

            <div v-else-if="item.auth.type === 'apiKey'" class="grid gap-2">
              <div class="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)_126px] gap-2">
                <div class="grid gap-1">
                  <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">Key 名称</span>
                  <Input
                    v-model="item.auth.key"
                    maxlength="256"
                    placeholder="X-API-Key"
                    :aria-label="`${item.name || '环境'} 的 API Key 名称`"
                    autocomplete="off"
                    spellcheck="false"
                  />
                </div>
                <div class="grid gap-1">
                  <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">Key 值</span>
                  <Input
                    v-model="item.auth.value"
                    maxlength="4000"
                    placeholder="值或 {{apiKey}}"
                    :aria-label="`${item.name || '环境'} 的 API Key 值`"
                    autocomplete="off"
                    spellcheck="false"
                  />
                </div>
                <div class="grid gap-1">
                  <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">位置</span>
                  <Select
                    v-model="item.auth.location"
                    :aria-label="`${item.name || '环境'} 的 API Key 位置`"
                  >
                    <option value="header">Header</option>
                    <option value="query">Query</option>
                  </Select>
                </div>
              </div>
            </div>

            <p v-else class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
              该环境下默认不附加鉴权；API 请求认证选「跟随环境」时按无认证发送。
            </p>
          </div>
        </div>
        <span class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          默认内置开发环境、测试环境、生产环境；API 请求填相对路径（/api/...）、baseUrl 或环境变量（双花括号变量名）时会按所选环境解析。
        </span>
      </div>

      <label class="ws-field flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">Swagger 同步地址</span>
        <Input
          v-model="swaggerUrl"
          maxlength="2048"
          placeholder="/v3/api-docs 或 https://dev.example.com/v3/api-docs"
          aria-label="Swagger 同步地址"
          autocomplete="off"
          spellcheck="false"
        />
        <span class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
          可选。填 Swagger / OpenAPI 的 JSON 文档地址，以 / 开头时按所选环境 URL 拼接；导入 Swagger 时自动带入，导入成功后也会记住填写的地址。
        </span>
      </label>

      <div class="ws-field flex flex-col gap-2">
        <div class="flex items-center justify-between">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">代码仓库</span>
          <button
            type="button"
            class="rounded-lg px-2 py-1 text-[12px] font-medium text-[#18181b] transition-colors hover:bg-black/[0.05] disabled:opacity-40 dark:text-[#ededed] dark:hover:bg-white/[0.08]"
            :disabled="repos.length >= 10"
            @click="addRepo"
          >添加仓库</button>
        </div>
        <p v-if="!repos.length" class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">还没有关联仓库。填写后可以在项目卡片和 Git 历史里按仓库查看。</p>
        <div
          v-for="(repo, index) in repos"
          :key="repo.id"
          class="flex flex-col gap-2 rounded-[12px] border border-black/[0.08] p-3 dark:border-white/10"
        >
          <div class="flex items-center gap-2">
            <Input v-model="repo.name" maxlength="50" placeholder="仓库名，如 前端" />
            <Select v-model="repo.platform" class="w-[104px] shrink-0 pl-2.5 pr-7" aria-label="代码仓库平台">
              <option v-for="item in REPO_PLATFORMS" :key="item.value" :value="item.value">
                {{ item.label }}
              </option>
            </Select>
            <button
              type="button"
              class="shrink-0 rounded-lg px-2 py-1.5 text-[12px] text-[#dc2626] transition-colors hover:bg-[#dc2626]/[0.08]"
              @click="removeRepo(index)"
            >删除</button>
          </div>
          <Input
            v-model="repo.url"
            maxlength="500"
            placeholder="仓库地址，如 https://github.com/owner/repo"
            @blur="onRepoUrl(repo)"
          />
          <div class="flex items-center gap-2">
            <Input v-model="repo.branch" maxlength="100" placeholder="默认分支，如 main" />
            <Input
              v-if="standalone"
              v-model="repo.localPath"
              maxlength="500"
              placeholder="本地文件夹，如 D:/Projects/foo"
            />
          </div>
        </div>
        <span class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          平台会按地址自动识别，可手动修改{{ standalone ? '；本地文件夹用于本机同步 Git 历史' : '' }}。
        </span>
      </div>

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
  </Modal>
</template>
