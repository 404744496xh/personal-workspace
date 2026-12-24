<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ApiError } from '../../shared/api'
import { lockBodyScroll, unlockBodyScroll } from '../../shared/lib/dialog'
import { changePassword, createApiToken, getAuthMe, getWorkspaceSettings, listApiTokens, revokeApiToken, saveWorkspaceSettings, testAiConnection, updateProfile } from './api'
import { getReportDefaults } from '../reports/api'
import { listTodos } from '../todos/api'
import type { AiModelConfig, AiTestResult, WorkspaceProfile, WorkspaceSettings } from './types'
import type { Todo } from '../todos/types'
import type { ApiTokenRow, AuthUser } from './api'
import { uploadAttachment } from '../../shared/api'
import { messageOf } from '../../shared/utils'
import { AVATAR_PRESETS } from './avatars'
import {
  NAV_ITEMS,
  isNavHidden,
  moveNavByKey,
  navOrder,
  resetNavLayout,
  setNavHidden
} from '../../shared/nav'
import type { NavKey } from '../../shared/nav'
import {
  MAX_PROJECT_CARD_BUTTONS,
  PROJECT_CARD_ACTIONS,
  isProjectCardActionEnabled,
  moveProjectCardAction,
  projectCardOrder,
  resetProjectCardActions,
  setProjectCardActionEnabled
} from '../projects/cardActions'
import type { ProjectCardActionKey } from '../projects/cardActions'
import { useToast } from '../../shared/lib/toast'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import SearchSelect from '../../shared/components/ui/SearchSelect.vue'
import Select from '../../shared/components/ui/Select.vue'
import BackupView from './BackupView.vue'
import VaultView from '../vault/VaultView.vue'
import SkillsView from '../skills/SkillsView.vue'
import UsageGuide from './UsageGuide.vue'
import Toast from '../../shared/components/Toast.vue'
import Checkbox from '../../shared/components/ui/Checkbox.vue'
import Radio from '../../shared/components/ui/Radio.vue'
import TimeInput from '../../shared/components/ui/TimeInput.vue'

const props = defineProps<{ initialCategory?: string }>()
const emit = defineEmits<{
  close: []
  unauthorized: []
  profileUpdated: [profile: WorkspaceProfile]
}>()

const EMPTY: WorkspaceSettings = {
  collapseShortcut: 'z+d+v',
  quickTodoShortcut: 'n+t',
  searchShortcut: 's+s',
  prevNavShortcut: '[',
  nextNavShortcut: ']',
  aiBaseUrl: '',
  aiModel: '',
  aiApiKey: '',
  aiFeatureModels: {},
  reportOwnerName: '',
  reportGroupName: '',
  reportRequirements: '',
  weekTemplate: '',
  monthTemplate: '',
  yearTemplate: '',
  autoWeeklyEnabled: false,
  autoWeeklyDay: 5,
  autoWeeklyTime: '18:00',
  autoWeeklyTodo: '',
  autoMonthlyEnabled: false,
  autoMonthlyDay: 0,
  autoMonthlyTime: '18:00',
  autoMonthlyTodo: '',
  autoYearlyEnabled: false,
  autoYearlyMonth: 12,
  autoYearlyDay: 31,
  autoYearlyTime: '18:00',
  autoYearlyTodo: '',
  autoBackupEnabled: false,
  autoBackupTime: '03:00',
  autoBackupKeep: 7
}

type Category = 'guide' | 'nav' | 'projectCard' | 'shortcuts' | 'ai' | 'skills' | 'reports' | 'backup' | 'vault' | 'account'

function isCategory(value?: string): value is Category {
  return value === 'guide' || value === 'nav' || value === 'projectCard' || value === 'shortcuts'
    || value === 'ai' || value === 'skills' || value === 'reports'
    || value === 'backup' || value === 'vault' || value === 'account'
}

const BASE_CATEGORIES: { key: Category; label: string; keywords: string }[] = [
  { key: 'guide', label: '使用手册', keywords: '使用手册 使用说明 帮助 指南 教程 怎么用 上手 操作 概览 日历 趋势 统计 进行中 到期 待办 项目 环境 鉴权 认证 笔记 学习笔记 文件夹 本地 导入 导出 API 调试 Bearer Basic API Key 自动获取 Token 刷新 登录 环境变量 请求 响应 Swagger cURL FormData 文档 图 模板 大纲 报告 备份 保险箱 Skill MCP 工具箱 快捷键' },
  { key: 'nav', label: '导航', keywords: '导航 侧栏 侧边栏 排序 顺序 隐藏 显示 模块 菜单 待办 项目 笔记 命令 API 工具箱 文档 报告' },
  { key: 'projectCard', label: '项目卡片', keywords: '项目 卡片 按钮 操作 快捷 待办 文档 命令 AGENTS Wiki Git 历史 删除 排序 显示 隐藏' },
  { key: 'shortcuts', label: '快捷键', keywords: '快捷键 折叠 新建待办 搜索 键盘 切换模块 z+d+v n+t s+s' },
  { key: 'ai', label: 'AI 设置', keywords: 'AI 接口 地址 模型 API Key 连接 功能 分配 报告 待办 导入 笔记 修改 摘要 Wiki 助手' },
  { key: 'skills', label: 'Skill', keywords: 'Skill 技能 SKILL.md ZIP 导入 导出 关联项目 AGENTS repo-wiki archify MCP' },
  { key: 'reports', label: '报告', keywords: '报告 周报 月报 年终总结 模板 自动生成 负责人 团队 时间' },
  { key: 'backup', label: '数据备份', keywords: '备份 导出 导入 ZIP 数据 恢复 自动备份 定时 列表' },
  { key: 'vault', label: '保险箱', keywords: '保险箱 密码 密钥 密码本 凭据 API Key SSH 高德' }
]

// 账号分类在账号接口可用时展示
const ACCOUNT_CATEGORY = {
  key: 'account' as Category,
  label: '账号',
  keywords: '账号 用户 密码 令牌 token MCP 退出 管理后台'
}

type ReportTab = 'basic' | 'templates'

const REPORT_TABS: { key: ReportTab; label: string }[] = [
  { key: 'basic', label: '基本设置' },
  { key: 'templates', label: '报告模板' }
]

const WEEKDAYS = [
  { value: 1, label: '周一' },
  { value: 2, label: '周二' },
  { value: 3, label: '周三' },
  { value: 4, label: '周四' },
  { value: 5, label: '周五' },
  { value: 6, label: '周六' },
  { value: 7, label: '周日' }
]
const MONTHS = Array.from({ length: 12 }, (_, index) => index + 1)
const DAYS = Array.from({ length: 31 }, (_, index) => index + 1)

const AI_FEATURES: { key: string; label: string }[] = [
  { key: 'report', label: '报告生成' },
  { key: 'todo_import', label: '待办 AI 导入' },
  { key: 'note_edit', label: '笔记 AI 修改' },
  { key: 'note_summary', label: '笔记 AI 摘要' },
  { key: 'wiki', label: '项目 Wiki 生成' },
  { key: 'api_chat', label: 'API 调试助手' }
]

const form = ref<WorkspaceSettings>({ ...EMPTY })
// 兼容未返回 aiModels 的旧设置，退回单模型表单
const supportsAiModels = ref(false)
const backupSupported = ref(true)
const testingModelId = ref('')
const modelTestResults = ref<Record<string, AiTestResult>>({})
const modelTestErrors = ref<Record<string, string>>({})

function newModelId(): string {
  return typeof crypto !== 'undefined' && crypto.randomUUID
    ? crypto.randomUUID()
    : `model-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function currentModel(): AiModelConfig | undefined {
  const models = form.value.aiModels ?? []
  return models.find((item) => item.id === form.value.currentModelId) ?? models[0]
}

function addAiModel(): void {
  const models = form.value.aiModels ?? (form.value.aiModels = [])
  if (models.length >= 10) {
    show('最多配置 10 个 AI 模型')
    return
  }
  const model: AiModelConfig = {
    id: newModelId(),
    name: `模型 ${models.length + 1}`,
    baseUrl: '',
    model: '',
    apiKey: ''
  }
  models.push(model)
  if (!form.value.currentModelId) form.value.currentModelId = model.id
}

function removeAiModel(id: string): void {
  const models = form.value.aiModels ?? []
  const index = models.findIndex((item) => item.id === id)
  if (index < 0) return
  models.splice(index, 1)
  if (form.value.currentModelId === id) {
    form.value.currentModelId = models[0]?.id ?? ''
  }
  const featureModels = form.value.aiFeatureModels
  if (featureModels) {
    for (const [feature, modelId] of Object.entries(featureModels)) {
      if (modelId === id) delete featureModels[feature]
    }
  }
  delete modelTestResults.value[id]
  delete modelTestErrors.value[id]
}

function setFeatureModel(key: string, modelId: string): void {
  const map = form.value.aiFeatureModels ?? (form.value.aiFeatureModels = {})
  if (!modelId) {
    delete map[key]
    return
  }
  map[key] = modelId
}

function syncLegacyAiFields(): void {
  if (!supportsAiModels.value) return
  const model = currentModel()
  form.value.aiBaseUrl = model?.baseUrl ?? ''
  form.value.aiModel = model?.model ?? ''
  form.value.aiApiKey = model?.apiKey ?? ''
}
// 自动报告可选关联到具体待办；留空时沿用原来的同名待办自动匹配
const todos = ref<Todo[]>([])
// 只列未完成待办；当前已选中的保留，避免已保存的关联显示为空
function todoOptionsFor(current: string): { value: string; label: string }[] {
  const options = todos.value
    .filter((todo) => (!todo.completed && !todo.dismissed) || todo.name === current)
    .sort((left, right) => left.title.localeCompare(right.title, 'zh-CN'))
    .map((todo) => ({ value: todo.name, label: todo.title }))
  return [{ value: '', label: '自动匹配同名待办' }, ...options]
}
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const keyword = ref('')
const selected = ref<Category>(isCategory(props.initialCategory) ? props.initialCategory : 'shortcuts')
const reportTab = ref<ReportTab>('basic')
const testing = ref(false)
const testResult = ref<AiTestResult | null>(null)
const testError = ref('')
const { toast, show } = useToast()

const showAccount = ref(false)
const authUser = ref<AuthUser | null>(null)
const profileAvatar = ref('')
const avatarBusy = ref(false)
const avatarFailed = ref(false)
const avatarPickerOpen = ref(false)
const MAX_AVATAR_BYTES = 5 * 1024 * 1024
const tokens = ref<ApiTokenRow[]>([])
const accountError = ref('')
const accountMessage = ref('')
const profileName = ref('')
const oldPassword = ref('')
const newPassword = ref('')
const tokenName = ref('')
const createdToken = ref('')
const accountBusy = ref(false)

const navSettingsItems = computed(() => navOrder.value
  .map((key) => NAV_ITEMS.find((item) => item.key === key))
  .filter((item): item is (typeof NAV_ITEMS)[number] => Boolean(item)))

function toggleNavHidden(key: NavKey, event: Event): void {
  const visible = (event.target as HTMLInputElement).checked
  if (!setNavHidden(key, !visible)) {
    ;(event.target as HTMLInputElement).checked = true
    show('至少保留一个导航模块')
  }
}

function resetNav(): void {
  resetNavLayout()
  show('已恢复默认导航')
}

const projectCardActionItems = computed(() => projectCardOrder.value
  .map((key) => PROJECT_CARD_ACTIONS.find((item) => item.key === key))
  .filter((item): item is (typeof PROJECT_CARD_ACTIONS)[number] => Boolean(item)))

function toggleProjectCardAction(key: ProjectCardActionKey, event: Event): void {
  setProjectCardActionEnabled(key, (event.target as HTMLInputElement).checked)
}

function resetProjectCardActionsConfig(): void {
  resetProjectCardActions()
  show('已恢复默认项目卡片按钮')
}

const categories = computed(() => (
  showAccount.value ? [...BASE_CATEGORIES, ACCOUNT_CATEGORY] : BASE_CATEGORIES
))

const filtered = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  if (!term) return [selected.value]
  const matched = categories.value.filter((category) => category.keywords.toLowerCase().includes(term)
    || category.label.toLowerCase().includes(term))
  // 搜索时先列具体设置项，再把使用手册匹配章节放在最后，避免长说明挡住配置入口
  return [
    ...matched.filter((category) => category.key !== 'guide'),
    ...matched.filter((category) => category.key === 'guide')
  ].map((category) => category.key)
})

watch(keyword, (value) => {
  const term = value.trim()
  if (!term) return
  if (term.includes('模板')) {
    reportTab.value = 'templates'
  } else if (['写作', '负责人', '团队', '自动生成'].some((item) => term.includes(item))) {
    reportTab.value = 'basic'
  }
})

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  error.value = messageOf(err)
}

async function loadAccount(): Promise<void> {
  try {
    const me = await getAuthMe()
    authUser.value = me
    profileName.value = me.displayName
    profileAvatar.value = me.avatar ?? ''
    avatarFailed.value = false
    showAccount.value = true
    tokens.value = await listApiTokens()
  } catch {
    showAccount.value = false
  }
}
function accountMsg(text: string, ok = true): void {
  accountError.value = ok ? '' : text
  accountMessage.value = ok ? text : ''
}

function applyAuthProfile(me: AuthUser): void {
  authUser.value = me
  profileName.value = me.displayName
  profileAvatar.value = me.avatar ?? ''
  avatarFailed.value = false
  emit('profileUpdated', {
    username: me.username,
    displayName: me.displayName,
    avatar: me.avatar ?? ''
  })
}

async function saveProfile(): Promise<void> {
  if (accountBusy.value) return
  accountBusy.value = true
  try {
    applyAuthProfile(await updateProfile(profileName.value))
    accountMsg('显示名称已更新')
  } catch (err) {
    accountMsg(messageOf(err), false)
  } finally {
    accountBusy.value = false
  }
}

async function selectAvatar(avatar: string): Promise<void> {
  if (avatarBusy.value) return
  avatarBusy.value = true
  accountError.value = ''
  try {
    applyAuthProfile(await updateProfile(undefined, avatar))
    accountMsg(avatar ? '头像已更新' : '已恢复默认头像')
  } catch (err) {
    accountMsg(messageOf(err), false)
  } finally {
    avatarBusy.value = false
  }
}

async function onStandaloneAvatarUpload(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || avatarBusy.value) return
  accountError.value = ''
  if (!file.type.startsWith('image/')) {
    accountMsg('请选择图片文件', false)
    return
  }
  if (file.size > MAX_AVATAR_BYTES) {
    accountMsg('头像图片不能超过 5MB', false)
    return
  }
  avatarBusy.value = true
  try {
    const uploaded = await uploadAttachment(file)
    applyAuthProfile(await updateProfile(undefined, uploaded.url))
    accountMsg('头像已更新')
    avatarPickerOpen.value = false
  } catch (err) {
    accountMsg(messageOf(err), false)
  } finally {
    avatarBusy.value = false
  }
}

async function submitPassword(): Promise<void> {
  if (accountBusy.value) return
  accountBusy.value = true
  try {
    await changePassword(oldPassword.value, newPassword.value)
    oldPassword.value = ''
    newPassword.value = ''
    accountMsg('密码已更新，其他设备需要重新登录')
  } catch (err) {
    accountMsg(messageOf(err), false)
  } finally {
    accountBusy.value = false
  }
}

async function createToken(): Promise<void> {
  if (accountBusy.value) return
  accountBusy.value = true
  try {
    const created = await createApiToken(tokenName.value)
    createdToken.value = created.token
    tokenName.value = ''
    tokens.value = await listApiTokens()
    accountMsg('令牌已生成，请立即复制保存')
  } catch (err) {
    accountMsg(messageOf(err), false)
  } finally {
    accountBusy.value = false
  }
}

async function removeToken(id: string): Promise<void> {
  try {
    await revokeApiToken(id)
    tokens.value = tokens.value.filter((token) => token.id !== id)
    accountMsg('令牌已吊销')
  } catch (err) {
    accountMsg(messageOf(err), false)
  }
}

function formatDay(value: string | null): string {
  return value ? value.slice(0, 10) : '从未使用'
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const [settings, defaults, todoList] = await Promise.all([
      getWorkspaceSettings(),
      getReportDefaults().catch(() => null),
      listTodos({ size: 500 }).catch(() => null)
    ])
    form.value = settings
    supportsAiModels.value = Array.isArray(settings.aiModels)
    if (supportsAiModels.value) {
      form.value.aiModels = settings.aiModels ?? []
      form.value.aiFeatureModels = settings.aiFeatureModels ?? {}
      if (!form.value.currentModelId || !currentModel()) {
        form.value.currentModelId = form.value.aiModels[0]?.id ?? ''
      }
      syncLegacyAiFields()
    }
    if (todoList) {
      todos.value = todoList.items
      // 拉到完整列表时，把已被删除的选定待办清空，和生成时退回同名匹配的行为保持一致
      if (todoList.total <= todoList.items.length) {
        const names = new Set(todoList.items.map((todo) => todo.name))
        for (const key of ['autoWeeklyTodo', 'autoMonthlyTodo', 'autoYearlyTodo'] as const) {
          if (form.value[key] && !names.has(form.value[key])) form.value[key] = ''
        }
      }
    }
    if (defaults) {
      if (!form.value.reportRequirements.trim()) form.value.reportRequirements = defaults.requirements
      if (!form.value.weekTemplate.trim()) form.value.weekTemplate = defaults.weekTemplate
      if (!form.value.monthTemplate.trim()) form.value.monthTemplate = defaults.monthTemplate
      if (!form.value.yearTemplate.trim()) form.value.yearTemplate = defaults.yearTemplate
    }
  } catch (err) {
    handleError(err)
  } finally {
    loading.value = false
    void loadAccount()
  }
}

function setBackupKeep(event: Event): void {
  const value = Number((event.target as HTMLInputElement).value)
  form.value.autoBackupKeep = Number.isFinite(value) ? value : 7
}

async function save(): Promise<void> {
  if (saving.value) return
  saving.value = true
  error.value = ''
  try {
    if (supportsAiModels.value) {
      syncLegacyAiFields()
      if (!form.value.aiModels?.length) form.value.currentModelId = ''
    }
    form.value = await saveWorkspaceSettings(form.value)
    if (supportsAiModels.value) {
      supportsAiModels.value = Array.isArray(form.value.aiModels)
    }
    show('已保存设置；快捷键刷新页面后生效')
  } catch (err) {
    handleError(err)
  } finally {
    saving.value = false
  }
}

async function testAi(): Promise<void> {
  if (testing.value) return
  testing.value = true
  testResult.value = null
  testError.value = ''
  try {
    testResult.value = await testAiConnection({
      baseUrl: form.value.aiBaseUrl,
      model: form.value.aiModel,
      apiKey: form.value.aiApiKey
    })
    show('AI 连接成功')
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    testError.value = messageOf(err)
  } finally {
    testing.value = false
  }
}

async function testAiModel(model: AiModelConfig): Promise<void> {
  if (testingModelId.value) return
  testingModelId.value = model.id
  delete modelTestResults.value[model.id]
  delete modelTestErrors.value[model.id]
  try {
    modelTestResults.value[model.id] = await testAiConnection({
      baseUrl: model.baseUrl,
      model: model.model,
      apiKey: model.apiKey
    })
    show('AI 连接成功')
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    modelTestErrors.value[model.id] = messageOf(err)
  } finally {
    testingModelId.value = ''
  }
}

function selectCategory(key: Category): void {
  selected.value = key
  keyword.value = ''
}

function reloadPage(): void {
  window.location.reload()
}

watch(
  () => [
    form.value.aiBaseUrl,
    form.value.aiModel,
    form.value.aiApiKey,
    JSON.stringify(form.value.aiModels ?? []),
    form.value.currentModelId
  ],
  () => {
    testResult.value = null
    testError.value = ''
    modelTestResults.value = {}
    modelTestErrors.value = {}
  }
)

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') emit('close')
}

let previousFocus: HTMLElement | null = null

onMounted(() => {
  previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
  lockBodyScroll()
  document.addEventListener('keydown', onKeydown)
  void load()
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
    @mousedown.self="emit('close')"
  >
    <div
      class="ws-modal flex h-[min(88dvh,760px)] max-h-[calc(100dvh-2rem)] w-full flex-col overflow-hidden rounded-xl border border-black/[0.10] bg-white shadow-[0_24px_80px_rgba(0,0,0,0.22)] dark:border-white/10 dark:bg-[#111111]"
      :class="(selected === 'skills' || selected === 'guide') && !keyword ? 'max-w-[1180px]' : 'max-w-[980px]'"
      role="dialog"
      aria-modal="true"
      aria-label="设置"
    >
      <header class="flex items-center gap-2 border-b border-black/[0.06] px-4 py-3 dark:border-white/[0.08]">
        <h2 class="text-[15px] font-semibold tracking-[-0.01em]">设置</h2>
        <div class="relative min-w-0 flex-1 sm:ml-4 sm:min-w-[160px]">
          <Input
            v-model="keyword"
            name="settings-search"
            autocomplete="off"
            class="ws-search h-9 pl-9"
            placeholder="搜索设置"
          />
          <svg
            class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" />
            <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
          </svg>
        </div>
        <Button v-if="filtered.some((key) => key !== 'guide' && key !== 'skills')" size="sm" :disabled="saving || loading" @click="save">{{ saving ? '保存中…' : '保存' }}</Button>
        <button
          type="button"
          class="inline-flex h-8 w-8 items-center justify-center rounded-full text-[#52525b] transition-colors hover:bg-black/[0.05] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
          aria-label="关闭设置"
          @click="emit('close')"
        >
          <svg viewBox="0 0 16 16" class="h-4 w-4" fill="none" aria-hidden="true">
            <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
          </svg>
        </button>
      </header>

      <div class="flex min-h-0 flex-1 flex-col sm:flex-row">
        <nav class="flex shrink-0 gap-1 overflow-x-auto border-b border-black/[0.06] p-2 dark:border-white/[0.08] sm:w-[180px] sm:flex-col sm:overflow-y-auto sm:border-b-0 sm:border-r" aria-label="设置分类">
          <button
            v-for="category in categories"
            :key="category.key"
            type="button"
            class="flex w-auto shrink-0 items-center gap-2 whitespace-nowrap rounded-[8px] px-2.5 py-2 text-left text-[13px] font-medium transition-colors sm:w-full"
            :class="selected === category.key && !keyword
              ? 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]'
              : 'text-[#52525b] hover:bg-black/[0.04] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]'"
            @click="selectCategory(category.key)"
          >
            <svg v-if="category.key === 'guide'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v15H6.5A2.5 2.5 0 0 0 4 20V5.5Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
              <path d="M11 3h3.5A2.5 2.5 0 0 1 17 5.5V20a2.5 2.5 0 0 0-2.5-2H11" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
              <path d="M7 7h1.5M7 10h1.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            </svg>
            <svg v-else-if="category.key === 'nav'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3" y="4" width="18" height="16" rx="2" stroke="currentColor" stroke-width="1.5" />
              <path d="M9 4v16M12.5 9h5M12.5 13h5M12.5 17h3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            <svg v-else-if="category.key === 'projectCard'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3" y="4" width="18" height="16" rx="2" stroke="currentColor" stroke-width="1.5" />
              <path d="M6.5 8.5h5M6.5 12h8M6.5 15.5h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
              <circle cx="16.5" cy="8.5" r="1.4" fill="currentColor" />
            </svg>
            <svg v-else-if="category.key === 'shortcuts'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3" y="6" width="18" height="12" rx="2.5" stroke="currentColor" stroke-width="1.5" />
              <path d="M7 10h1M11 10h1M15 10h2M7 14h2M11 14h6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            <svg v-else-if="category.key === 'ai'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8L12 3Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
              <path d="M18 15l.9 2.1L21 18l-2.1.9L18 21l-.9-2.1L15 18l2.1-.9L18 15Z" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" />
            </svg>
            <svg v-else-if="category.key === 'skills'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M12 3.5l2 6.5 6.5 2-6.5 2-2 6.5-2-6.5L3.5 12l6.5-2 2-6.5Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
            </svg>
            <svg v-else-if="category.key === 'reports'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="4" y="3.5" width="16" height="17" rx="2" stroke="currentColor" stroke-width="1.5" />
              <path d="M8 16v-4M12 16V8M16 16v-6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            <svg v-else-if="category.key === 'account'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <circle cx="12" cy="8" r="3.5" stroke="currentColor" stroke-width="1.5" />
              <path d="M5 20c.8-3.4 3.6-5.5 7-5.5s6.2 2.1 7 5.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            <svg v-else-if="category.key === 'vault'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="5" y="10.5" width="14" height="9.5" rx="2.2" stroke="currentColor" stroke-width="1.5" />
              <path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
              <circle cx="12" cy="15.2" r="1.3" fill="currentColor" />
            </svg>
            <svg v-else class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3.5" y="4" width="17" height="5" rx="1.5" stroke="currentColor" stroke-width="1.5" />
              <path d="M5 9v9.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V9M10 13h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            {{ category.label }}</button>
        </nav>

        <div class="min-w-0 flex-1 overflow-y-auto p-4 sm:p-5">
          <p
            v-if="error"
            class="mb-4 rounded-[12px] bg-[#dc2626]/10 px-3 py-2 text-[12px] text-[#b91c1c] dark:text-[#f87171]"
          >
            {{ error }}
          </p>

          <div v-if="loading" class="flex flex-col gap-4">
            <div class="h-32 animate-pulse rounded-[14px] bg-black/[0.05] dark:bg-white/[0.06]"></div>
            <div class="h-48 animate-pulse rounded-[14px] bg-black/[0.05] dark:bg-white/[0.06]"></div>
          </div>

          <div v-else-if="!filtered.length" class="py-12 text-center text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
            没有匹配的设置
          </div>

          <template v-else>
            <template v-for="key in filtered" :key="key">
              <section v-if="key === 'guide'" class="mb-4">
                <UsageGuide :query="keyword" @clear-query="keyword = ''" />
              </section>

              <section v-else-if="key === 'nav'" class="mb-6">
                <div class="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 class="text-[16px] font-semibold">导航</h3>
                    <p class="mt-1 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
                      调整左侧模块顺序，或取消勾选隐藏模块；修改立即生效，无需点右上角保存。也可以直接在侧栏拖动模块排序。
                    </p>
                  </div>
                  <Button variant="ghost" size="sm" @click="resetNav">恢复默认</Button>
                </div>
                <div class="mt-4 flex flex-col gap-1.5">
                  <div
                    v-for="(item, index) in navSettingsItems"
                    :key="item.key"
                    class="flex items-center gap-2 rounded-[10px] border border-black/[0.07] px-2.5 py-2 transition-colors dark:border-white/[0.10]"
                    :class="isNavHidden(item.key)
                      ? 'bg-black/[0.02] text-[#a1a1aa] dark:bg-white/[0.02] dark:text-[#71717a]'
                      : ''"
                  >
                    <div class="flex shrink-0 items-center gap-0.5">
                      <button
                        type="button"
                        class="inline-flex h-7 w-7 items-center justify-center rounded-[8px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] disabled:opacity-30 disabled:hover:bg-transparent dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                        :disabled="index === 0"
                        :aria-label="`上移${item.label}`"
                        title="上移"
                        @click="moveNavByKey(item.key, -1)"
                      >
                        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                          <path d="M8 12.5V3.5M4.5 7L8 3.5 11.5 7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
                        </svg>
                      </button>
                      <button
                        type="button"
                        class="inline-flex h-7 w-7 items-center justify-center rounded-[8px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] disabled:opacity-30 disabled:hover:bg-transparent dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                        :disabled="index === navSettingsItems.length - 1"
                        :aria-label="`下移${item.label}`"
                        title="下移"
                        @click="moveNavByKey(item.key, 1)"
                      >
                        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                          <path d="M8 3.5v9M4.5 9L8 12.5 11.5 9" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
                        </svg>
                      </button>
                    </div>
                    <div class="min-w-0 flex-1">
                      <p class="text-[13px] font-medium">{{ item.label }}</p>
                      <p class="truncate text-[11px] text-[#52525b] dark:text-[#a1a1a1]">{{ item.subtitle }}</p>
                    </div>
                    <label class="flex shrink-0 cursor-pointer items-center gap-1.5 text-[12px]">
                      <Checkbox
                        class="h-4 w-4"
                        :checked="!isNavHidden(item.key)"
                        @change="toggleNavHidden(item.key, $event)"
                      />
                      <span>显示</span>
                    </label>
                  </div>
                </div>
              </section>

              <section v-else-if="key === 'projectCard'" class="mb-6">
                <div class="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 class="text-[16px] font-semibold">项目卡片按钮</h3>
                    <p class="mt-1 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
                      调整项目卡片右上角的快捷按钮顺序和显隐；每张卡片最多直接显示 {{ MAX_PROJECT_CARD_BUTTONS }} 个按钮（含固定显示在最后的删除按钮），超出的按这里的顺序取前 {{ MAX_PROJECT_CARD_BUTTONS - 1 }} 个。修改立即生效，右键菜单仍包含全部操作。
                    </p>
                  </div>
                  <Button variant="ghost" size="sm" @click="resetProjectCardActionsConfig">恢复默认</Button>
                </div>
                <div class="mt-4 flex flex-col gap-1.5">
                  <div
                    v-for="(item, index) in projectCardActionItems"
                    :key="item.key"
                    class="flex items-center gap-2 rounded-[10px] border border-black/[0.07] px-2.5 py-2 transition-colors dark:border-white/[0.10]"
                    :class="isProjectCardActionEnabled(item.key)
                      ? ''
                      : 'bg-black/[0.02] text-[#a1a1aa] dark:bg-white/[0.02] dark:text-[#71717a]'"
                  >
                    <span class="w-5 shrink-0 text-center text-[11px] tabular-nums text-[#a1a1aa] dark:text-[#71717a]">
                      {{ index + 1 }}
                    </span>
                    <div class="flex shrink-0 items-center gap-0.5">
                      <button
                        type="button"
                        class="inline-flex h-7 w-7 items-center justify-center rounded-[8px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] disabled:opacity-30 disabled:hover:bg-transparent dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                        :disabled="index === 0"
                        :aria-label="`上移${item.label}`"
                        title="上移"
                        @click="moveProjectCardAction(item.key, -1)"
                      >
                        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                          <path d="M8 12.5V3.5M4.5 7L8 3.5 11.5 7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
                        </svg>
                      </button>
                      <button
                        type="button"
                        class="inline-flex h-7 w-7 items-center justify-center rounded-[8px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] disabled:opacity-30 disabled:hover:bg-transparent dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                        :disabled="index === projectCardActionItems.length - 1"
                        :aria-label="`下移${item.label}`"
                        title="下移"
                        @click="moveProjectCardAction(item.key, 1)"
                      >
                        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                          <path d="M8 3.5v9M4.5 9L8 12.5 11.5 9" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
                        </svg>
                      </button>
                    </div>
                    <div class="min-w-0 flex-1">
                      <p class="text-[13px] font-medium">{{ item.label }}</p>
                      <p class="truncate text-[11px] text-[#52525b] dark:text-[#a1a1a1]">{{ item.subtitle }}</p>
                    </div>
                    <label class="flex shrink-0 cursor-pointer items-center gap-1.5 text-[12px]">
                      <Checkbox
                        class="h-4 w-4"
                        :checked="isProjectCardActionEnabled(item.key)"
                        @change="toggleProjectCardAction(item.key, $event)"
                      />
                      <span>启用</span>
                    </label>
                  </div>
                </div>
              </section>

              <section v-else-if="key === 'shortcuts'" class="mb-6">
                <div class="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 class="text-[16px] font-semibold">快捷键</h3>
                    <p class="mt-1 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
                      连续按键按顺序写（如 z+d+v），带修饰键的组合键写 alt+arrowup；焦点不在输入框或编辑器时生效，保存后刷新页面生效
                    </p>
                  </div>
                  <Button variant="ghost" size="sm" @click="reloadPage">刷新页面</Button>
                </div>
                <div class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">折叠全部</span>
                    <Input v-model="form.collapseShortcut" placeholder="z+d+v" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">新建待办</span>
                    <Input v-model="form.quickTodoShortcut" placeholder="n+t" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">全局搜索</span>
                    <Input v-model="form.searchShortcut" placeholder="s+s" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">上一个模块</span>
                    <Input v-model="form.prevNavShortcut" placeholder="[" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">下一个模块</span>
                    <Input v-model="form.nextNavShortcut" placeholder="]" />
                  </label>
                </div>
                <p class="mt-4 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
                  内置快捷键：Ctrl / Cmd + K 全局搜索、/ 聚焦当前页搜索、? 打开快捷键面板。
                </p>
              </section>

              <section v-else-if="key === 'ai'" class="mb-6">
                <h3 class="text-[16px] font-semibold">AI 设置</h3>
                <p class="mt-1 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
                  OpenAI 兼容接口，API Key 只保存在服务端；留空则关闭 AI 识别
                </p>
                <p class="mt-1 text-[11px] leading-relaxed text-[#a1a1aa] dark:text-[#a1a1aa]">
                  OpenCode Go：接口地址填 https://opencode.ai/inference/go/v1，模型名从 /v1/models 里选，例如 deepseek-v4.1-flash
                </p>
                <div v-if="supportsAiModels" class="mt-4 flex flex-col gap-3">
                  <div
                    v-for="model in form.aiModels ?? []"
                    :key="model.id"
                    class="rounded-xl border p-3 transition-colors"
                    :class="form.currentModelId === model.id
                      ? 'border-black/20 bg-black/[0.02] dark:border-white/25 dark:bg-white/[0.04]'
                      : 'border-black/[0.08] dark:border-white/[0.08]'"
                  >
                    <div class="flex items-center gap-2">
                      <label class="flex cursor-pointer items-center gap-2 text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">
                        <Radio
                          v-model="form.currentModelId"
                          class="h-3.5 w-3.5"
                          :value="model.id"
                          :aria-label="`使用 ${model.name || model.model || '该模型'}`"
                        />
                        当前使用
                      </label>
                      <Input v-model="model.name" class="max-w-[200px]" maxlength="100" placeholder="模型备注名" />
                      <Button
                        variant="ghost"
                        size="icon"
                        class="ml-auto text-[#a1a1aa] hover:text-[#dc2626] dark:text-[#a1a1a1]"
                        aria-label="删除模型"
                        title="删除模型"
                        @click="removeAiModel(model.id)"
                      >
                        <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                          <path d="M3 4.5h10M6.5 4.5V3h3v1.5M5 4.5l.5 8h5l.5-8" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" />
                        </svg>
                      </Button>
                    </div>
                    <div class="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <label class="flex flex-col gap-1">
                        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">接口地址</span>
                        <Input v-model="model.baseUrl" placeholder="https://api.deepseek.com/v1" />
                      </label>
                      <label class="flex flex-col gap-1">
                        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">模型名</span>
                        <Input v-model="model.model" placeholder="deepseek-chat" />
                      </label>
                      <label class="flex flex-col gap-1 sm:col-span-2">
                        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">API Key</span>
                        <Input v-model="model.apiKey" type="password" placeholder="留空则不启用 AI" autocomplete="off" />
                      </label>
                    </div>
                    <div class="mt-2 flex flex-wrap items-center gap-2">
                      <Button
                        variant="ghost"
                        size="sm"
                        :disabled="!!testingModelId"
                        @click="testAiModel(model)"
                      >
                        {{ testingModelId === model.id ? '测试中…' : '测试连接' }}
                      </Button>
                      <span
                        v-if="modelTestResults[model.id]"
                        class="text-[12px] font-medium text-[#1D7A3C] dark:text-[#5FD98B]"
                      >
                        连接成功 · {{ modelTestResults[model.id].model }} · {{ modelTestResults[model.id].latencyMs }}ms
                      </span>
                      <span
                        v-else-if="modelTestErrors[model.id]"
                        class="text-[12px] text-[#b91c1c] dark:text-[#f87171]"
                      >
                        {{ modelTestErrors[model.id] }}
                      </span>
                    </div>
                  </div>
                  <div class="flex flex-wrap items-center gap-2">
                    <Button variant="secondary" size="sm" @click="addAiModel">添加模型</Button>
                    <span class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">最多 10 个；报告页可以临时切到其他模型</span>
                  </div>
                  <div class="rounded-xl border border-black/[0.08] p-3 dark:border-white/[0.08]">
                    <div class="flex flex-wrap items-center justify-between gap-2">
                      <p class="text-[13px] font-medium">各功能使用的模型</p>
                      <span class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">未指定时跟随当前模型</span>
                    </div>
                    <div class="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <label
                        v-for="feature in AI_FEATURES"
                        :key="feature.key"
                        class="flex items-center justify-between gap-3 rounded-lg bg-black/[0.02] px-3 py-2 dark:bg-white/[0.04]"
                      >
                        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">{{ feature.label }}</span>
                        <Select
                          :model-value="form.aiFeatureModels?.[feature.key] ?? ''"
                          class="h-8 w-[170px] shrink-0 pl-2.5 pr-7 text-[12px]"
                          :aria-label="`${feature.label}使用的模型`"
                          @update:model-value="setFeatureModel(feature.key, String($event))"
                        >
                          <option value="">跟随当前模型</option>
                          <option v-for="model in form.aiModels ?? []" :key="model.id" :value="model.id">
                            {{ model.name || model.model || '未命名模型' }}
                          </option>
                        </Select>
                      </label>
                    </div>
                  </div>
                </div>

                <div v-else class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">接口地址</span>
                    <Input v-model="form.aiBaseUrl" placeholder="https://api.deepseek.com/v1" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">模型名</span>
                    <Input v-model="form.aiModel" placeholder="deepseek-chat" />
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">API Key</span>
                    <Input v-model="form.aiApiKey" type="password" placeholder="留空则不启用 AI" autocomplete="off" />
                  </label>
                  <div class="flex flex-wrap items-center gap-2 sm:col-span-2">
                    <Button variant="ghost" size="sm" :disabled="testing" @click="testAi">
                      {{ testing ? '测试中…' : '测试连接' }}
                    </Button>
                    <span v-if="testResult" class="text-[12px] font-medium text-[#1D7A3C] dark:text-[#5FD98B]">
                      连接成功 · {{ testResult.model }} · {{ testResult.latencyMs }}ms
                    </span>
                    <span v-else-if="testError" class="text-[12px] text-[#b91c1c] dark:text-[#f87171]">
                      {{ testError }}
                    </span>
                  </div>
                </div>
              </section>

              <section v-else-if="key === 'skills'" class="mb-6">
                <div class="mb-4">
                  <h3 class="text-[16px] font-semibold">Skill 管理</h3>
                  <p class="mt-1 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
                    上传或编辑 Skill 包并关联项目；项目卡片上的「Skill」入口可直接调整项目关联。
                  </p>
                </div>
                <SkillsView @unauthorized="emit('unauthorized')" />
              </section>

              <section v-else-if="key === 'reports'" class="mb-6">
                <div
                  class="mb-4 inline-flex items-center gap-1 rounded-[10px] bg-black/[0.04] p-1 dark:bg-white/[0.06]"
                  role="tablist"
                  aria-label="报告设置分类"
                >
                  <button
                    v-for="tab in REPORT_TABS"
                    :key="tab.key"
                    type="button"
                    role="tab"
                    :aria-selected="reportTab === tab.key"
                    class="rounded-[8px] px-3 py-1.5 text-[12px] font-medium transition-colors"
                    :class="reportTab === tab.key
                      ? 'bg-white text-[#18181b] shadow-sm dark:bg-white/[0.12] dark:text-[#ededed]'
                      : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
                    @click="reportTab = tab.key"
                  >
                    {{ tab.label }}
                  </button>
                </div>

                <template v-if="reportTab === 'basic'">
                  <h3 class="text-[16px] font-semibold">报告设置</h3>
                  <p class="mt-1 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
                    报告人、团队名称和通用写作要求会应用到周报、月报和年终总结
                  </p>
                  <div class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">

                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">报告人姓名</span>
                    <Input v-model="form.reportOwnerName" placeholder="负责人一栏使用，留空用账号显示名" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">团队 / 分组名称</span>
                    <Input v-model="form.reportGroupName" placeholder="填写后输出「团队名1130-1206」抬头" />
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">通用写作要求</span>
                    <textarea
                      v-model="form.reportRequirements"
                      spellcheck="false"
                      placeholder="留空使用内置通用要求：结果导向、一分钟读完、按模块归纳、不编造数据"
                      class="min-h-[120px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 text-[12px] leading-relaxed outline-none focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                  </div>

                  <div class="mt-5 rounded-[12px] bg-black/[0.03] p-3 dark:bg-white/[0.04]">
                  <h4 class="text-[13px] font-semibold">自动生成</h4>
                  <p class="mt-0.5 text-[11px] leading-relaxed text-[#a1a1aa]">
                    按服务器时区执行，日期和时间都可改；到点后当天内可补跑，生成后写入同标题报告文档。第一次使用需保存一次设置，定时任务才会记录执行账号。关联待办留空时沿用原来的同名待办自动匹配，生成完成后会把关联待办标记为完成。
                  </p>
                  <div class="mt-3 flex flex-col gap-2">
                    <div class="flex flex-wrap items-center gap-2 text-[12px]">
                      <label class="flex items-center gap-2">
                        <Checkbox v-model="form.autoWeeklyEnabled" class="h-4 w-4" />
                        <span class="w-[64px] font-medium">周报</span>
                      </label>
                      <span class="text-[#52525b] dark:text-[#a1a1a1]">每周</span>
                      <Select v-model="form.autoWeeklyDay" class="h-8 w-[84px] shrink-0 pl-2.5 pr-7 text-[12px]" aria-label="每周生成日">
                        <option v-for="day in WEEKDAYS" :key="day.value" :value="day.value">{{ day.label }}</option>
                      </Select>
                      <TimeInput v-model="form.autoWeeklyTime" class="h-8 w-[92px] shrink-0" aria-label="周报生成时间" />
                      <span class="ml-auto flex items-center gap-1.5">
                        <span class="text-[#52525b] dark:text-[#a1a1a1]">关联待办</span>
                        <SearchSelect
                          v-model="form.autoWeeklyTodo"
                          :options="todoOptionsFor(form.autoWeeklyTodo)"
                          placeholder="自动匹配同名待办"
                          aria-label="周报关联待办"
                          class="h-8 w-[200px]"
                        />
                      </span>
                    </div>
                    <div class="flex flex-wrap items-center gap-2 text-[12px]">
                      <label class="flex items-center gap-2">
                        <Checkbox v-model="form.autoMonthlyEnabled" class="h-4 w-4" />
                        <span class="w-[64px] font-medium">月报</span>
                      </label>
                      <span class="text-[#52525b] dark:text-[#a1a1a1]">每月</span>
                      <Select v-model="form.autoMonthlyDay" class="h-8 w-[124px] shrink-0 pl-2.5 pr-7 text-[12px]" aria-label="每月生成日">
                        <option :value="-1">最后一个工作日</option>
                        <option :value="0">最后一天</option>
                        <option v-for="day in DAYS" :key="day" :value="day">{{ day }} 日</option>
                      </Select>
                      <TimeInput v-model="form.autoMonthlyTime" class="h-8 w-[92px] shrink-0" aria-label="月报生成时间" />
                      <span class="ml-auto flex items-center gap-1.5">
                        <span class="text-[#52525b] dark:text-[#a1a1a1]">关联待办</span>
                        <SearchSelect
                          v-model="form.autoMonthlyTodo"
                          :options="todoOptionsFor(form.autoMonthlyTodo)"
                          placeholder="自动匹配同名待办"
                          aria-label="月报关联待办"
                          class="h-8 w-[200px]"
                        />
                      </span>
                    </div>
                    <div class="flex flex-wrap items-center gap-2 text-[12px]">
                      <label class="flex items-center gap-2">
                        <Checkbox v-model="form.autoYearlyEnabled" class="h-4 w-4" />
                        <span class="w-[64px] font-medium">年终总结</span>
                      </label>
                      <span class="text-[#52525b] dark:text-[#a1a1a1]">每年</span>
                      <Select v-model="form.autoYearlyMonth" class="h-8 w-[76px] shrink-0 pl-2.5 pr-7 text-[12px]" aria-label="每年生成月份">
                        <option v-for="month in MONTHS" :key="month" :value="month">{{ month }} 月</option>
                      </Select>
                      <Select v-model="form.autoYearlyDay" class="h-8 w-[76px] shrink-0 pl-2.5 pr-7 text-[12px]" aria-label="每年生成日">
                        <option v-for="day in DAYS" :key="day" :value="day">{{ day }} 日</option>
                      </Select>
                      <TimeInput v-model="form.autoYearlyTime" class="h-8 w-[92px] shrink-0" aria-label="年终总结生成时间" />
                      <span class="ml-auto flex items-center gap-1.5">
                        <span class="text-[#52525b] dark:text-[#a1a1a1]">关联待办</span>
                        <SearchSelect
                          v-model="form.autoYearlyTodo"
                          :options="todoOptionsFor(form.autoYearlyTodo)"
                          placeholder="自动匹配同名待办"
                          aria-label="年终总结关联待办"
                          class="h-8 w-[200px]"
                        />
                      </span>
                    </div>
                  </div>
                </div>
                </template>

                <template v-else>
                  <h3 class="text-[16px] font-semibold">报告模板</h3>
                  <p class="mt-1 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
                    周报、月报、年终总结各自使用一份模板；留空使用内置模板
                  </p>
                  <div class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">周报模板</span>
                    <textarea
                      v-model="form.weekTemplate"
                      spellcheck="false"
                      placeholder="留空使用内置周报模板"
                      class="min-h-[200px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12px] leading-relaxed outline-none focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">月报模板</span>
                    <textarea
                      v-model="form.monthTemplate"
                      spellcheck="false"
                      placeholder="留空使用内置月报模板"
                      class="min-h-[200px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12px] leading-relaxed outline-none focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">年终总结模板</span>
                    <textarea
                      v-model="form.yearTemplate"
                      spellcheck="false"
                      placeholder="留空使用内置年终总结模板"
                      class="min-h-[240px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12px] leading-relaxed outline-none focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                  </div>
                </template>
              </section>

              <section v-else-if="key === 'vault'" class="mb-6">
                <VaultView @unauthorized="emit('unauthorized')" />
              </section>

              <section v-else-if="key === 'account'" class="mb-6">
                <h3 class="text-[16px] font-semibold">账号</h3>
                <p class="mt-1 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
                  这里只影响你自己的账号，修改立即生效，不需要点右上角保存
                </p>
                <p v-if="accountError" class="mt-3 rounded-[12px] bg-[#dc2626]/10 px-3 py-2 text-[12px] text-[#b91c1c] dark:text-[#f87171]">
                  {{ accountError }}
                </p>
                <p v-else-if="accountMessage" class="mt-3 rounded-[12px] bg-[#16a34a]/10 px-3 py-2 text-[12px] text-[#15803d] dark:text-[#4ade80]">
                  {{ accountMessage }}
                </p>

                <div class="mt-4 rounded-[12px] border border-black/[0.07] p-4 dark:border-white/[0.10]">
                  <div class="flex flex-wrap items-center gap-3">
                    <img
                      v-if="profileAvatar && !avatarFailed"
                      :src="profileAvatar"
                      alt=""
                      class="h-12 w-12 shrink-0 rounded-full object-cover"
                      @error="avatarFailed = true"
                    >
                    <span
                      v-else
                      class="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-black/[0.06] text-[16px] font-semibold text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]"
                    >
                      {{ (profileName || authUser?.username || '?').slice(0, 1).toUpperCase() }}
                    </span>
                    <div class="min-w-0">
                      <p class="text-[13px] font-medium">用户名</p>
                      <p class="truncate text-[12px] text-[#52525b] dark:text-[#a1a1a1]">{{ authUser?.username }}</p>
                    </div>
                    <span
                      class="rounded-full bg-black/[0.05] px-2.5 py-1 text-[11px] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
                    >
                      {{ authUser?.role === 'admin' ? '管理员' : '成员' }}
                    </span>
                    <button
                      type="button"
                      class="ml-auto inline-flex min-h-8 items-center rounded-full bg-black/[0.05] px-3 text-[12px] font-medium text-[#18181b] transition-colors hover:bg-black/[0.08] disabled:opacity-60 dark:bg-white/[0.08] dark:text-[#ededed] dark:hover:bg-white/[0.12]"
                      :disabled="avatarBusy"
                      @click="avatarPickerOpen = !avatarPickerOpen"
                    >
                      {{ avatarBusy ? '处理中…' : avatarPickerOpen ? '收起头像' : '选择头像' }}
                    </button>
                  </div>
                  <div
                    v-if="avatarPickerOpen"
                    class="mt-3 rounded-[12px] border border-black/[0.07] p-3 dark:border-white/[0.10]"
                  >
                    <p class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">选择预设头像</p>
                    <div class="mt-2 grid grid-cols-6 gap-2 sm:grid-cols-12">
                      <button
                        v-for="preset in AVATAR_PRESETS"
                        :key="preset.key"
                        type="button"
                        class="aspect-square overflow-hidden rounded-full transition-opacity hover:opacity-85 disabled:opacity-60"
                        :class="profileAvatar === preset.url
                          ? 'ring-2 ring-[#18181b] ring-offset-2 dark:ring-[#ededed] dark:ring-offset-[#111113]'
                          : ''"
                        :title="preset.label"
                        :aria-label="preset.label"
                        :disabled="avatarBusy"
                        @click="selectAvatar(preset.url)"
                      >
                        <img :src="preset.url" alt="" class="h-full w-full" />
                      </button>
                    </div>
                    <div class="mt-3 flex flex-wrap items-center gap-2">
                      <label
                        class="inline-flex min-h-8 cursor-pointer items-center rounded-full bg-black/[0.05] px-3 text-[12px] font-medium text-[#18181b] transition-colors hover:bg-black/[0.08] dark:bg-white/[0.08] dark:text-[#ededed] dark:hover:bg-white/[0.12]"
                        :class="avatarBusy ? 'pointer-events-none opacity-60' : ''"
                      >
                        上传图片
                        <input
                          type="file"
                          accept="image/*"
                          class="hidden"
                          :disabled="avatarBusy"
                          @change="onStandaloneAvatarUpload"
                        >
                      </label>
                      <Button
                        v-if="profileAvatar"
                        variant="ghost"
                        size="sm"
                        :disabled="avatarBusy"
                        @click="selectAvatar('')"
                      >恢复默认</Button>
                      <span class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">PNG / JPG / GIF / WebP，不超过 5MB</span>
                    </div>
                  </div>
                  <div class="mt-3 flex flex-wrap items-end gap-2">
                    <label class="flex min-w-[220px] flex-1 flex-col gap-1">
                      <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">显示名称</span>
                      <Input v-model="profileName" placeholder="页面右上角显示的名字" />
                    </label>
                    <Button size="sm" :disabled="accountBusy" @click="saveProfile">保存</Button>
                  </div>
                  <div class="mt-3 flex flex-wrap gap-4 text-[12px]">
                    <a v-if="authUser?.role === 'admin'" href="/admin" target="_blank" class="text-[#18181b] hover:underline dark:text-[#ededed]">
                      打开管理后台 →
                    </a>
                    <a href="/logout" class="text-[#52525b] hover:underline dark:text-[#a1a1a1]">退出登录</a>
                  </div>
                </div>

                <div class="mt-4 rounded-[12px] border border-black/[0.07] p-4 dark:border-white/[0.10]">
                  <p class="text-[13px] font-medium">修改密码</p>
                  <p class="mt-1 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">至少 10 位，含字母和数字；修改后其他设备会退出登录</p>
                  <div class="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Input v-model="oldPassword" type="password" placeholder="原密码" autocomplete="current-password" />
                    <Input v-model="newPassword" type="password" placeholder="新密码" autocomplete="new-password" />
                  </div>
                  <Button class="mt-3" size="sm" :disabled="accountBusy" @click="submitPassword">更新密码</Button>
                </div>

                <div class="mt-4 rounded-[12px] border border-black/[0.07] p-4 dark:border-white/[0.10]">
                  <p class="text-[13px] font-medium">MCP / API 令牌</p>
                  <p class="mt-1 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
                    给子智能体或脚本用，请求头带 Authorization: Bearer；令牌只显示一次
                  </p>
                  <div class="mt-3 flex flex-wrap items-center gap-2">
                    <Input v-model="tokenName" class="max-w-[240px]" placeholder="令牌名称，例如 MCP" />
                    <Button size="sm" :disabled="accountBusy" @click="createToken">生成令牌</Button>
                  </div>
                  <pre v-if="createdToken" class="mt-3 overflow-x-auto rounded-[10px] bg-black/[0.05] px-3 py-2 text-[12px] dark:bg-white/[0.08]">{{ createdToken }}</pre>
                  <ul v-if="tokens.length" class="mt-3 divide-y divide-black/[0.06] text-[12px] dark:divide-white/[0.08]">
                    <li v-for="token in tokens" :key="token.id" class="flex items-center justify-between gap-3 py-2">
                      <span>
                        {{ token.name }}
                        <span class="text-[#52525b] dark:text-[#a1a1a1]">· 创建 {{ formatDay(token.createdAt) }} · 最近 {{ formatDay(token.lastUsedAt) }}</span>
                      </span>
                      <button type="button" class="text-[#b91c1c] hover:underline dark:text-[#f87171]" @click="removeToken(token.id)">吊销</button>
                    </li>
                  </ul>
                  <p v-else class="mt-3 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">还没有令牌</p>
                </div>
              </section>

              <section v-else-if="key === 'backup'" class="mb-4">
                <h3 class="mb-3 text-[16px] font-semibold">数据备份</h3>
                <div
                  v-if="backupSupported"
                  class="mb-4 rounded-[12px] bg-black/[0.03] p-3 dark:bg-white/[0.04]"
                >
                  <h4 class="text-[13px] font-semibold">自动备份</h4>
                  <p class="mt-1 text-[11px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
                    按服务器时区每天执行一次；当天到点后允许补跑，只保留最近 N 份自动备份，手动和恢复前备份不会自动删除。
                  </p>
                  <div class="mt-3 flex flex-wrap items-center gap-2 text-[12px]">
                    <label class="flex cursor-pointer items-center gap-2">
                      <Checkbox
                        v-model="form.autoBackupEnabled"
                        class="h-4 w-4"
                      />
                      <span class="w-[64px]">启用</span>
                    </label>
                    <span class="text-[#52525b] dark:text-[#a1a1a1]">每天</span>
                    <TimeInput v-model="form.autoBackupTime" class="h-8 w-[92px] shrink-0" aria-label="自动备份时间" />
                    <span class="text-[#52525b] dark:text-[#a1a1a1]">执行，保留最近</span>
                    <input
                      type="number"
                      min="1"
                      max="50"
                      class="ws-time-input w-[72px]"
                      :value="form.autoBackupKeep"
                      aria-label="自动备份保留份数"
                      @input="setBackupKeep"
                    />
                    <span class="text-[#52525b] dark:text-[#a1a1a1]">份</span>
                  </div>
                </div>
                <BackupView @unauthorized="emit('unauthorized')" @supported="backupSupported = $event" />
              </section>
            </template>
          </template>
        </div>
      </div>
    </div>

    <Toast :message="toast" />
  </div>
</template>
