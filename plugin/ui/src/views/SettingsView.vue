<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  ApiError,
  changePassword,
  createApiToken,
  getAuthMe,
  getReportDefaults,
  getWorkspaceProfile,
  getWorkspaceSettings,
  listApiTokens,
  listTodos,
  revokeApiToken,
  saveHaloDisplayName,
  saveWorkspaceSettings,
  testAiConnection,
  updateProfile,
  uploadHaloAvatar
} from '../api'
import type { AiTestResult, Todo, WorkspaceProfile, WorkspaceSettings } from '../types'
import type { ApiTokenRow, AuthUser } from '../api'
import { messageOf } from '../utils'
import { useToast } from '../lib/toast'
import Button from '../components/ui/Button.vue'
import Input from '../components/ui/Input.vue'
import SearchSelect from '../components/ui/SearchSelect.vue'
import BackupView from './BackupView.vue'
import Toast from '../components/Toast.vue'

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
  aiBaseUrl: '',
  aiModel: '',
  aiApiKey: '',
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
  autoYearlyTodo: ''
}

type Category = 'shortcuts' | 'ai' | 'reports' | 'backup' | 'account'

function isCategory(value?: string): value is Category {
  return value === 'shortcuts' || value === 'ai' || value === 'reports'
    || value === 'backup' || value === 'account'
}

const BASE_CATEGORIES: { key: Category; label: string; keywords: string }[] = [
  { key: 'shortcuts', label: '快捷键', keywords: '快捷键 折叠 新建待办 搜索 键盘 z+d+v n+t s+s' },
  { key: 'ai', label: 'AI 设置', keywords: 'AI 接口 地址 模型 API Key 连接' },
  { key: 'reports', label: '报告', keywords: '报告 周报 月报 年终总结 模板 自动生成 负责人 团队 时间' },
  { key: 'backup', label: '数据备份', keywords: '备份 导出 导入 ZIP 数据 恢复' }
]

// 账号分类只在独立服务里出现；Halo 插件没有 /auth 接口，加载失败就隐藏
const ACCOUNT_CATEGORY = {
  key: 'account' as Category,
  label: '账号',
  keywords: '账号 用户 密码 令牌 token MCP 退出 管理后台'
}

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

const form = ref<WorkspaceSettings>({ ...EMPTY })
// 自动报告可选关联到具体待办；留空时沿用原来的同名待办自动匹配
const todos = ref<Todo[]>([])
const todoOptions = computed(() => [
  { value: '', label: '自动匹配同名待办' },
  ...[...todos.value]
    .sort((left, right) => left.title.localeCompare(right.title, 'zh-CN'))
    .map((todo) => ({ value: todo.name, label: todo.title }))
])
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const keyword = ref('')
const selected = ref<Category>(isCategory(props.initialCategory) ? props.initialCategory : 'shortcuts')
const testing = ref(false)
const testResult = ref<AiTestResult | null>(null)
const testError = ref('')
const { toast, show } = useToast()

const showAccount = ref(false)
const authUser = ref<AuthUser | null>(null)
const haloProfile = ref<WorkspaceProfile | null>(null)
const profileAvatar = ref('')
const avatarBusy = ref(false)
const avatarFailed = ref(false)
const tokens = ref<ApiTokenRow[]>([])
const accountError = ref('')
const accountMessage = ref('')
const profileName = ref('')
const oldPassword = ref('')
const newPassword = ref('')
const tokenName = ref('')
const createdToken = ref('')
const accountBusy = ref(false)

const categories = computed(() => (
  showAccount.value ? [...BASE_CATEGORIES, ACCOUNT_CATEGORY] : BASE_CATEGORIES
))

const filtered = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  if (!term) return [selected.value]
  return categories.value
    .filter((category) => category.keywords.toLowerCase().includes(term)
      || category.label.toLowerCase().includes(term))
    .map((category) => category.key)
})

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  error.value = messageOf(err)
}

async function loadAccount(): Promise<void> {
  // 插件环境直接读 Halo 用户；独立服务没有这个接口，退回自己的账号接口
  try {
    const profile = await getWorkspaceProfile()
    haloProfile.value = profile
    authUser.value = {
      username: profile.username,
      displayName: profile.displayName,
      role: 'member',
      legacy: false
    }
    profileName.value = profile.displayName
    profileAvatar.value = profile.avatar
    avatarFailed.value = false
    showAccount.value = true
    return
  } catch {
    haloProfile.value = null
  }
  try {
    const me = await getAuthMe()
    authUser.value = me
    profileName.value = me.displayName
    showAccount.value = true
    tokens.value = await listApiTokens()
  } catch {
    // 两边都不可用时隐藏账号分类
    showAccount.value = false
  }
}

function accountMsg(text: string, ok = true): void {
  accountError.value = ok ? '' : text
  accountMessage.value = ok ? text : ''
}

function applyProfile(profile: WorkspaceProfile): void {
  haloProfile.value = profile
  profileName.value = profile.displayName
  profileAvatar.value = profile.avatar
  avatarFailed.value = false
  emit('profileUpdated', profile)
}

async function saveProfile(): Promise<void> {
  if (accountBusy.value) return
  accountBusy.value = true
  try {
    if (haloProfile.value) {
      applyProfile(await saveHaloDisplayName(profileName.value))
      accountMsg('已同步到 Halo 账号')
    } else {
      const me = await updateProfile(profileName.value)
      authUser.value = me
      profileName.value = me.displayName
      accountMsg('显示名称已更新')
    }
  } catch (err) {
    accountMsg(messageOf(err), false)
  } finally {
    accountBusy.value = false
  }
}

async function onAvatarFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || !haloProfile.value || avatarBusy.value) return
  avatarBusy.value = true
  accountError.value = ''
  const previous = profileAvatar.value
  try {
    await uploadHaloAvatar(file)
    // Halo 的头像 URL 由后台 reconciler 回填，等 spec.avatar 变化后再刷新
    for (let attempt = 0; attempt < 8; attempt += 1) {
      const profile = await getWorkspaceProfile()
      if (profile.avatar && profile.avatar !== previous) {
        applyProfile(profile)
        accountMsg('头像已同步到 Halo 账号')
        return
      }
      await new Promise((resolve) => window.setTimeout(resolve, 400))
    }
    applyProfile(await getWorkspaceProfile())
    accountMsg('头像已上传，稍后会显示新头像')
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

async function save(): Promise<void> {
  if (saving.value) return
  saving.value = true
  error.value = ''
  try {
    form.value = await saveWorkspaceSettings(form.value)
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

function selectCategory(key: Category): void {
  selected.value = key
  keyword.value = ''
}

function reloadPage(): void {
  window.location.reload()
}

watch(() => [form.value.aiBaseUrl, form.value.aiModel, form.value.aiApiKey], () => {
  testResult.value = null
  testError.value = ''
})

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') emit('close')
}

onMounted(() => {
  document.addEventListener('keydown', onKeydown)
  void load()
})
onUnmounted(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <div
    class="fixed inset-0 z-[1000] flex items-center justify-center bg-black/40 p-4 backdrop-blur-[2px]"
    @mousedown.self="emit('close')"
  >
    <div
      class="flex h-[min(84vh,760px)] w-full max-w-[980px] flex-col overflow-hidden rounded-[16px] border border-white/30 bg-white/[0.96] shadow-[0_24px_80px_rgba(0,0,0,0.22)] backdrop-blur-xl saturate-[180%] dark:border-white/10 dark:bg-[#1c1c1e]/[0.97]"
      role="dialog"
      aria-modal="true"
      aria-label="设置"
    >
      <header class="flex items-center gap-2 border-b border-black/[0.06] px-4 py-3 dark:border-white/[0.08]">
        <h2 class="text-[15px] font-semibold tracking-[-0.01em]">设置</h2>
        <div class="relative ml-4 min-w-[160px] flex-1">
          <Input v-model="keyword" class="ws-search h-9 pl-9" placeholder="搜索设置" />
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
        <Button size="sm" :disabled="saving || loading" @click="save">{{ saving ? '保存中…' : '保存' }}</Button>
        <button
          type="button"
          class="inline-flex h-8 w-8 items-center justify-center rounded-full text-[#6e6e73] transition-colors hover:bg-black/[0.05] hover:text-[#1d1d1f] dark:text-[#98989d] dark:hover:bg-white/[0.08] dark:hover:text-[#f5f5f7]"
          aria-label="关闭设置"
          @click="emit('close')"
        >
          <svg viewBox="0 0 16 16" class="h-4 w-4" fill="none" aria-hidden="true">
            <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
          </svg>
        </button>
      </header>

      <div class="flex min-h-0 flex-1">
        <nav class="w-[180px] shrink-0 overflow-y-auto border-r border-black/[0.06] p-2 dark:border-white/[0.08]" aria-label="设置分类">
          <button
            v-for="category in categories"
            :key="category.key"
            type="button"
            class="flex w-full items-center gap-2 rounded-[8px] px-2.5 py-2 text-left text-[13px] font-medium transition-colors"
            :class="selected === category.key && !keyword
              ? 'bg-[#007AFF]/[0.10] text-[#0062CC] dark:bg-[#0A84FF]/[0.16] dark:text-[#64B5FF]'
              : 'text-[#6e6e73] hover:bg-black/[0.04] dark:text-[#98989d] dark:hover:bg-white/[0.06]'"
            @click="selectCategory(category.key)"
          >
            <svg v-if="category.key === 'shortcuts'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3" y="6" width="18" height="12" rx="2.5" stroke="currentColor" stroke-width="1.5" />
              <path d="M7 10h1M11 10h1M15 10h2M7 14h2M11 14h6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            <svg v-else-if="category.key === 'ai'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8L12 3Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
              <path d="M18 15l.9 2.1L21 18l-2.1.9L18 21l-.9-2.1L15 18l2.1-.9L18 15Z" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" />
            </svg>
            <svg v-else-if="category.key === 'reports'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="4" y="3.5" width="16" height="17" rx="2" stroke="currentColor" stroke-width="1.5" />
              <path d="M8 16v-4M12 16V8M16 16v-6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            <svg v-else-if="category.key === 'account'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <circle cx="12" cy="8" r="3.5" stroke="currentColor" stroke-width="1.5" />
              <path d="M5 20c.8-3.4 3.6-5.5 7-5.5s6.2 2.1 7 5.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            <svg v-else class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3.5" y="4" width="17" height="5" rx="1.5" stroke="currentColor" stroke-width="1.5" />
              <path d="M5 9v9.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V9M10 13h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            {{ category.label }}</button>
        </nav>

        <div class="min-w-0 flex-1 overflow-y-auto p-5">
          <p
            v-if="error"
            class="mb-4 rounded-[12px] bg-[#FF3B30]/10 px-3 py-2 text-[12px] text-[#D70015] dark:text-[#FF6961]"
          >
            {{ error }}
          </p>

          <div v-if="loading" class="flex flex-col gap-4">
            <div class="h-32 animate-pulse rounded-[14px] bg-black/[0.05] dark:bg-white/[0.06]"></div>
            <div class="h-48 animate-pulse rounded-[14px] bg-black/[0.05] dark:bg-white/[0.06]"></div>
          </div>

          <div v-else-if="!filtered.length" class="py-12 text-center text-[13px] text-[#6e6e73] dark:text-[#98989d]">
            没有匹配的设置
          </div>

          <template v-else>
            <template v-for="key in filtered" :key="key">
              <section v-if="key === 'shortcuts'" class="mb-6">
                <div class="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 class="text-[16px] font-semibold">快捷键</h3>
                    <p class="mt-1 text-[12px] leading-relaxed text-[#6e6e73] dark:text-[#98989d]">
                      用 + 分隔，按顺序按下；焦点不在输入框或编辑器时生效，保存后刷新页面生效
                    </p>
                  </div>
                  <Button variant="ghost" size="sm" @click="reloadPage">刷新页面</Button>
                </div>
                <div class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">折叠全部</span>
                    <Input v-model="form.collapseShortcut" placeholder="z+d+v" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">新建待办</span>
                    <Input v-model="form.quickTodoShortcut" placeholder="n+t" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">全局搜索</span>
                    <Input v-model="form.searchShortcut" placeholder="s+s" />
                  </label>
                </div>
              </section>

              <section v-else-if="key === 'ai'" class="mb-6">
                <h3 class="text-[16px] font-semibold">AI 设置</h3>
                <p class="mt-1 text-[12px] leading-relaxed text-[#6e6e73] dark:text-[#98989d]">
                  OpenAI 兼容接口，API Key 只保存在服务端；留空则关闭 AI 识别
                </p>
                <p class="mt-1 text-[11px] leading-relaxed text-[#8e8e93] dark:text-[#8e8e93]">
                  OpenCode Go：接口地址填 https://opencode.ai/inference/go/v1，模型名从 /v1/models 里选，例如 deepseek-v4.1-flash
                </p>
                <div class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">接口地址</span>
                    <Input v-model="form.aiBaseUrl" placeholder="https://api.deepseek.com/v1" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">模型名</span>
                    <Input v-model="form.aiModel" placeholder="deepseek-chat" />
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">API Key</span>
                    <Input v-model="form.aiApiKey" type="password" placeholder="留空则不启用 AI" autocomplete="off" />
                  </label>
                  <div class="flex flex-wrap items-center gap-2 sm:col-span-2">
                    <Button variant="ghost" size="sm" :disabled="testing" @click="testAi">
                      {{ testing ? '测试中…' : '测试连接' }}
                    </Button>
                    <span v-if="testResult" class="text-[12px] font-medium text-[#1D7A3C] dark:text-[#5FD98B]">
                      连接成功 · {{ testResult.model }} · {{ testResult.latencyMs }}ms
                    </span>
                    <span v-else-if="testError" class="text-[12px] text-[#D70015] dark:text-[#FF6961]">
                      {{ testError }}
                    </span>
                  </div>
                </div>
              </section>

              <section v-else-if="key === 'reports'" class="mb-6">
                <h3 class="text-[16px] font-semibold">报告</h3>
                <p class="mt-1 text-[12px] leading-relaxed text-[#6e6e73] dark:text-[#98989d]">
                  周报、月报、年终总结各自使用一份模板；通用写作要求会叠加到三种报告上
                </p>
                <div class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">报告人姓名</span>
                    <Input v-model="form.reportOwnerName" placeholder="负责人一栏使用，留空用 Halo 昵称" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">团队 / 分组名称</span>
                    <Input v-model="form.reportGroupName" placeholder="填写后输出「团队名1130-1206」抬头" />
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">通用写作要求</span>
                    <textarea
                      v-model="form.reportRequirements"
                      spellcheck="false"
                      placeholder="留空使用内置通用要求：结果导向、一分钟读完、按模块归纳、不编造数据"
                      class="min-h-[120px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 text-[12px] leading-relaxed outline-none focus:border-[#007AFF]/50 focus:ring-[3px] focus:ring-[#007AFF]/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">周报模板</span>
                    <textarea
                      v-model="form.weekTemplate"
                      spellcheck="false"
                      placeholder="留空使用内置周报模板"
                      class="min-h-[200px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12px] leading-relaxed outline-none focus:border-[#007AFF]/50 focus:ring-[3px] focus:ring-[#007AFF]/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">月报模板</span>
                    <textarea
                      v-model="form.monthTemplate"
                      spellcheck="false"
                      placeholder="留空使用内置月报模板"
                      class="min-h-[200px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12px] leading-relaxed outline-none focus:border-[#007AFF]/50 focus:ring-[3px] focus:ring-[#007AFF]/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">年终总结模板</span>
                    <textarea
                      v-model="form.yearTemplate"
                      spellcheck="false"
                      placeholder="留空使用内置年终总结模板"
                      class="min-h-[240px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12px] leading-relaxed outline-none focus:border-[#007AFF]/50 focus:ring-[3px] focus:ring-[#007AFF]/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                </div>

                <div class="mt-5 rounded-[12px] bg-black/[0.03] p-3 dark:bg-white/[0.04]">
                  <h4 class="text-[13px] font-semibold">自动生成</h4>
                  <p class="mt-0.5 text-[11px] leading-relaxed text-[#8e8e93]">
                    按服务器时区执行，日期和时间都可改；到点后当天内可补跑，生成后写入同标题报告文档。第一次使用需保存一次设置，定时任务才会记录执行账号。关联待办留空时沿用原来的同名待办自动匹配。
                  </p>
                  <div class="mt-3 flex flex-col gap-2">
                    <div class="flex flex-wrap items-center gap-2 text-[12px]">
                      <label class="flex items-center gap-2">
                        <input v-model="form.autoWeeklyEnabled" type="checkbox" class="h-4 w-4 accent-[#007AFF]">
                        <span class="w-[64px] font-medium">周报</span>
                      </label>
                      <span class="text-[#6e6e73] dark:text-[#98989d]">每周</span>
                      <select v-model.number="form.autoWeeklyDay" class="ws-time-input">
                        <option v-for="day in WEEKDAYS" :key="day.value" :value="day.value">{{ day.label }}</option>
                      </select>
                      <input v-model="form.autoWeeklyTime" type="time" class="ws-time-input">
                      <span class="ml-auto flex items-center gap-1.5">
                        <span class="text-[#6e6e73] dark:text-[#98989d]">关联待办</span>
                        <SearchSelect
                          v-model="form.autoWeeklyTodo"
                          :options="todoOptions"
                          placeholder="自动匹配同名待办"
                          aria-label="周报关联待办"
                          class="h-8 w-[200px]"
                        />
                      </span>
                    </div>
                    <div class="flex flex-wrap items-center gap-2 text-[12px]">
                      <label class="flex items-center gap-2">
                        <input v-model="form.autoMonthlyEnabled" type="checkbox" class="h-4 w-4 accent-[#007AFF]">
                        <span class="w-[64px] font-medium">月报</span>
                      </label>
                      <span class="text-[#6e6e73] dark:text-[#98989d]">每月</span>
                      <select v-model.number="form.autoMonthlyDay" class="ws-time-input">
                        <option :value="0">最后一天</option>
                        <option v-for="day in DAYS" :key="day" :value="day">{{ day }} 日</option>
                      </select>
                      <input v-model="form.autoMonthlyTime" type="time" class="ws-time-input">
                      <span class="ml-auto flex items-center gap-1.5">
                        <span class="text-[#6e6e73] dark:text-[#98989d]">关联待办</span>
                        <SearchSelect
                          v-model="form.autoMonthlyTodo"
                          :options="todoOptions"
                          placeholder="自动匹配同名待办"
                          aria-label="月报关联待办"
                          class="h-8 w-[200px]"
                        />
                      </span>
                    </div>
                    <div class="flex flex-wrap items-center gap-2 text-[12px]">
                      <label class="flex items-center gap-2">
                        <input v-model="form.autoYearlyEnabled" type="checkbox" class="h-4 w-4 accent-[#007AFF]">
                        <span class="w-[64px] font-medium">年终总结</span>
                      </label>
                      <span class="text-[#6e6e73] dark:text-[#98989d]">每年</span>
                      <select v-model.number="form.autoYearlyMonth" class="ws-time-input">
                        <option v-for="month in MONTHS" :key="month" :value="month">{{ month }} 月</option>
                      </select>
                      <select v-model.number="form.autoYearlyDay" class="ws-time-input">
                        <option v-for="day in DAYS" :key="day" :value="day">{{ day }} 日</option>
                      </select>
                      <input v-model="form.autoYearlyTime" type="time" class="ws-time-input">
                      <span class="ml-auto flex items-center gap-1.5">
                        <span class="text-[#6e6e73] dark:text-[#98989d]">关联待办</span>
                        <SearchSelect
                          v-model="form.autoYearlyTodo"
                          :options="todoOptions"
                          placeholder="自动匹配同名待办"
                          aria-label="年终总结关联待办"
                          class="h-8 w-[200px]"
                        />
                      </span>
                    </div>
                  </div>
                </div>
              </section>

              <section v-else-if="key === 'account'" class="mb-6">
                <h3 class="text-[16px] font-semibold">账号</h3>
                <p class="mt-1 text-[12px] leading-relaxed text-[#6e6e73] dark:text-[#98989d]">
                  {{ haloProfile ? '头像和昵称直接读写 Halo 用户资料，修改立即同步' : '这里只影响你自己的账号，修改立即生效，不需要点右上角保存' }}
                </p>
                <p v-if="accountError" class="mt-3 rounded-[12px] bg-[#FF3B30]/10 px-3 py-2 text-[12px] text-[#D70015] dark:text-[#FF6961]">
                  {{ accountError }}
                </p>
                <p v-else-if="accountMessage" class="mt-3 rounded-[12px] bg-[#34C759]/10 px-3 py-2 text-[12px] text-[#248A3D] dark:text-[#30D158]">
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
                      class="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-[#007AFF]/[0.12] text-[16px] font-semibold text-[#007AFF] dark:bg-[#0A84FF]/[0.18] dark:text-[#64B5FF]"
                    >
                      {{ (profileName || authUser?.username || '?').slice(0, 1).toUpperCase() }}
                    </span>
                    <div class="min-w-0">
                      <p class="text-[13px] font-medium">{{ haloProfile ? 'Halo 账号' : '用户名' }}</p>
                      <p class="truncate text-[12px] text-[#6e6e73] dark:text-[#98989d]">{{ authUser?.username }}</p>
                    </div>
                    <span
                      v-if="!haloProfile"
                      class="rounded-full bg-black/[0.05] px-2.5 py-1 text-[11px] text-[#6e6e73] dark:bg-white/[0.08] dark:text-[#98989d]"
                    >
                      {{ authUser?.role === 'admin' ? '管理员' : '成员' }}
                    </span>
                    <label
                      v-if="haloProfile"
                      class="ml-auto inline-flex min-h-8 cursor-pointer items-center rounded-full bg-black/[0.05] px-3 text-[12px] font-medium text-[#1d1d1f] transition-colors hover:bg-black/[0.08] dark:bg-white/[0.08] dark:text-[#f5f5f7] dark:hover:bg-white/[0.12]"
                      :class="avatarBusy ? 'pointer-events-none opacity-60' : ''"
                    >
                      {{ avatarBusy ? '上传中…' : '更换头像' }}
                      <input
                        type="file"
                        accept="image/*"
                        class="hidden"
                        :disabled="avatarBusy"
                        @change="onAvatarFile"
                      >
                    </label>
                  </div>
                  <p v-if="haloProfile" class="mt-2 text-[11px] leading-relaxed text-[#8e8e93]">
                    头像和昵称直接读取 Halo 用户资料，保存后会同步到 Halo 账号
                  </p>
                  <div class="mt-3 flex flex-wrap items-end gap-2">
                    <label class="flex min-w-[220px] flex-1 flex-col gap-1">
                      <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">显示名称</span>
                      <Input v-model="profileName" :placeholder="haloProfile ? '同步到 Halo 的昵称' : '页面右上角显示的名字'" />
                    </label>
                    <Button size="sm" :disabled="accountBusy" @click="saveProfile">保存</Button>
                  </div>
                  <div class="mt-3 flex flex-wrap gap-4 text-[12px]">
                    <a v-if="!haloProfile && authUser?.role === 'admin'" href="/admin" target="_blank" class="text-[#007AFF] hover:underline dark:text-[#64B5FF]">
                      打开管理后台 →
                    </a>
                    <a href="/logout" class="text-[#6e6e73] hover:underline dark:text-[#98989d]">退出登录</a>
                  </div>
                </div>

                <div v-if="!haloProfile" class="mt-4 rounded-[12px] border border-black/[0.07] p-4 dark:border-white/[0.10]">
                  <p class="text-[13px] font-medium">修改密码</p>
                  <p class="mt-1 text-[12px] text-[#6e6e73] dark:text-[#98989d]">至少 10 位，含字母和数字；修改后其他设备会退出登录</p>
                  <div class="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Input v-model="oldPassword" type="password" placeholder="原密码" autocomplete="current-password" />
                    <Input v-model="newPassword" type="password" placeholder="新密码" autocomplete="new-password" />
                  </div>
                  <Button class="mt-3" size="sm" :disabled="accountBusy" @click="submitPassword">更新密码</Button>
                </div>

                <div v-if="!haloProfile" class="mt-4 rounded-[12px] border border-black/[0.07] p-4 dark:border-white/[0.10]">
                  <p class="text-[13px] font-medium">MCP / API 令牌</p>
                  <p class="mt-1 text-[12px] text-[#6e6e73] dark:text-[#98989d]">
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
                        <span class="text-[#6e6e73] dark:text-[#98989d]">· 创建 {{ formatDay(token.createdAt) }} · 最近 {{ formatDay(token.lastUsedAt) }}</span>
                      </span>
                      <button type="button" class="text-[#D70015] hover:underline dark:text-[#FF6961]" @click="removeToken(token.id)">吊销</button>
                    </li>
                  </ul>
                  <p v-else class="mt-3 text-[12px] text-[#6e6e73] dark:text-[#98989d]">还没有令牌</p>
                </div>
              </section>

              <section v-else-if="key === 'backup'" class="mb-4">
                <h3 class="mb-3 text-[16px] font-semibold">数据备份</h3>
                <BackupView @unauthorized="emit('unauthorized')" />
              </section>
            </template>
          </template>
        </div>
      </div>
    </div>

    <Toast :message="toast" />
  </div>
</template>
