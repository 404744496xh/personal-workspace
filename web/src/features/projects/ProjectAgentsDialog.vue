<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import type { Project } from './types'
import type { SkillSummary } from '../skills/types'
import { getProjectAgents, saveProjectAgents, syncProjectLocal } from './api'
import { copyText, messageOf } from '../../shared/utils'
import { projectStatusMeta, projectStatusOf } from './projectStatus'
import { markdownToHtml } from '../../shared/vditor'
import Modal from '../../shared/components/ui/Modal.vue'
import Button from '../../shared/components/ui/Button.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import { useToast } from '../../shared/lib/toast'
import { isStandalone } from '../../shared/platform'
import Toast from '../../shared/components/Toast.vue'

const props = defineProps<{ project: Project; skills?: SkillSummary[] }>()
const emit = defineEmits<{ close: []; saved: []; synced: [] }>()

const content = ref('')
const initial = ref('')
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const tab = ref<'edit' | 'preview'>('edit')
const rendered = ref('')
const previewing = ref(false)
const confirmDiscard = ref(false)
const { toast, show } = useToast()
const standalone = isStandalone()
const syncing = ref(false)
const confirmSync = ref(false)
const hasLocal = computed(() =>
  (props.project.repos ?? []).some((repo) => !!repo.localPath)
)

const statusLabel = computed(() => projectStatusMeta(projectStatusOf(props.project)).label)
const dirty = computed(() => content.value !== initial.value)
const linkedSkills = computed(() => (props.skills ?? [])
  .filter((skill) => skill.projects.includes(props.project.name)))

function template(): string {
  const tags = props.project.modules.length ? props.project.modules.join('、') : '无'
  const environments = (props.project.environments ?? [])
    .filter((item) => item.url)
    .slice(0, 5)
    .map((item) => `${item.name} ${item.url}`)
    .join('、') || '待补充'
  const skills = linkedSkills.value.length
    ? linkedSkills.value.map((skill) => skill.title).join('、')
    : '未关联'
  const note = props.project.note?.trim() || '待补充'
  return `# AGENTS.md

## 项目概览

- 项目：${props.project.title}
- 当前状态：${statusLabel.value}
- 标签：${tags}
- 项目说明：${note}

## 技术栈与运行

- 语言 / 框架：
- 本地启动：
- 测试命令：

## 目录与分层

- 关键目录：
- 分层 / 依赖方向：
- 公共组件与工具位置：

## 编码约定

- 命名与格式：
- 错误处理：
- 日志与配置：
- 禁止事项：

## 测试与验收

- 单元测试：
- 手工验证：
- 合并前检查：

## 常用命令

\`\`\`bash
# 安装依赖
# 启动开发
# 运行测试
# 构建
\`\`\`

## 上下文

- 关联 Skill：${skills}
- 关键文档：
- 环境 URL：${environments}
`
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const agents = await getProjectAgents(props.project.name)
    content.value = agents.content ?? ''
    initial.value = content.value
  } catch (err) {
    error.value = messageOf(err)
  } finally {
    loading.value = false
  }
}

async function runSync(): Promise<void> {
  if (syncing.value) return
  syncing.value = true
  error.value = ''
  try {
    const result = await syncProjectLocal(props.project.name)
    await load()
    const parts: string[] = []
    if (result.agents) parts.push('AGENTS')
    if (result.skills.length) parts.push(`${result.skills.length} 个技能`)
    show(parts.length
      ? `已同步 ${parts.join(' 和 ')}`
      : result.warnings[0] || '没有可同步的内容')
    emit('synced')
  } catch (err) {
    error.value = messageOf(err)
  } finally {
    syncing.value = false
  }
}

function syncLocal(): void {
  if (syncing.value) return
  if (dirty.value) {
    confirmSync.value = true
    return
  }
  void runSync()
}

function confirmAndSync(): void {
  confirmSync.value = false
  void runSync()
}

function insertTemplate(): void {
  if (content.value.trim()) {
    show('已有内容，先清空再插入模板')
    return
  }
  content.value = template()
}

async function save(): Promise<void> {
  if (saving.value) return
  saving.value = true
  error.value = ''
  try {
    await saveProjectAgents(props.project.name, content.value)
    initial.value = content.value
    show('已保存 AGENTS.md')
    emit('saved')
  } catch (err) {
    error.value = messageOf(err)
  } finally {
    saving.value = false
  }
}

function copy(): void {
  void copyText(content.value).then((ok) => show(ok ? '已复制 AGENTS.md' : '复制失败'))
}

function requestClose(): void {
  if (saving.value) return
  if (dirty.value) {
    confirmDiscard.value = true
    return
  }
  emit('close')
}

function discardAndClose(): void {
  confirmDiscard.value = false
  emit('close')
}

function refreshPreview(): void {
  if (previewing.value) return
  previewing.value = true
  void markdownToHtml(content.value)
    .then((html) => { rendered.value = html })
    .catch(() => { rendered.value = '<p>预览失败</p>' })
    .finally(() => { previewing.value = false })
}

watch(tab, (next) => {
  if (next === 'preview') refreshPreview()
})
watch(content, () => {
  if (tab.value === 'preview') refreshPreview()
})

function onKeydown(event: KeyboardEvent): void {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault()
    void save()
  }
  if (event.key === 'Escape' && !confirmDiscard.value) requestClose()
}

onMounted(() => {
  document.addEventListener('keydown', onKeydown)
  void load()
})
onUnmounted(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <Modal :title="`AGENTS.md · ${project.title}`" size="wide" @close="requestClose">
    <div class="flex flex-col gap-3">
      <div class="flex flex-wrap items-center gap-2">
        <span class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          一个项目一份，供 Agent 读取项目约定
        </span>
        <div class="ml-auto flex items-center gap-2">
          <div class="inline-flex rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]">
            <button
              type="button"
              class="rounded-full px-3 py-1 text-[12px] font-medium transition-colors"
              :class="tab === 'edit'
                ? 'bg-white text-[#18181b] shadow-sm dark:bg-white/[0.12] dark:text-[#ededed]'
                : 'text-[#52525b] dark:text-[#a1a1a1]'"
              @click="tab = 'edit'"
            >编辑</button>
            <button
              type="button"
              class="rounded-full px-3 py-1 text-[12px] font-medium transition-colors"
              :class="tab === 'preview'
                ? 'bg-white text-[#18181b] shadow-sm dark:bg-white/[0.12] dark:text-[#ededed]'
                : 'text-[#52525b] dark:text-[#a1a1a1]'"
              @click="tab = 'preview'"
            >预览</button>
          </div>
          <Button variant="ghost" size="sm" :disabled="loading" @click="insertTemplate">插入模板</Button>
          <Button variant="ghost" size="sm" :disabled="loading" @click="copy">复制</Button>
        </div>
      </div>

      <div v-if="linkedSkills.length" class="flex flex-wrap items-center gap-1.5 rounded-[12px] bg-black/[0.03] px-3 py-2 dark:bg-white/[0.04]">
        <span class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">关联 Skill</span>
        <span
          v-for="skill in linkedSkills"
          :key="skill.name"
          class="rounded-full bg-black/[0.06] px-2 py-0.5 text-[11px] font-medium text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]"
        >{{ skill.title }}</span>
      </div>

      <p v-if="error" class="rounded-[12px] bg-[#dc2626]/10 px-3 py-2 text-[12px] text-[#b91c1c] dark:text-[#f87171]">
        {{ error }}
      </p>

      <div v-if="loading" class="h-[420px] animate-pulse rounded-[12px] bg-black/[0.05] dark:bg-white/[0.06]"></div>

      <template v-else>
        <textarea
          v-if="tab === 'edit'"
          v-model="content"
          spellcheck="false"
          placeholder="还没有 AGENTS.md，点「插入模板」开始写"
          class="min-h-[420px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12.5px] leading-relaxed outline-none focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
        ></textarea>
        <div
          v-else
          class="ws-agents-preview vditor-reset min-h-[420px] overflow-y-auto rounded-[12px] border border-black/[0.08] bg-white/70 p-4 dark:border-white/[0.10] dark:bg-[#111113]/70"
        >
          <div v-if="previewing" class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">预览生成中…</div>
          <div v-else-if="rendered" v-html="rendered"></div>
          <div v-else class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">还没有内容</div>
        </div>
      </template>

      <div class="flex flex-wrap items-center gap-2">
        <span class="text-[11px] text-[#a1a1aa]">
          {{ content.length }} 字符<template v-if="dirty"> · 未保存</template> · Ctrl/⌘+S 保存
        </span>
        <div class="ml-auto flex items-center gap-2">
          <Button
            v-if="standalone && hasLocal"
            variant="secondary"
            :disabled="syncing || saving || loading"
            @click="syncLocal"
          >{{ syncing ? '同步中…' : '从本地同步' }}</Button>
          <Button variant="ghost" :disabled="saving" @click="requestClose">取消</Button>
          <Button :disabled="saving || loading" @click="save">{{ saving ? '保存中…' : '保存' }}</Button>
        </div>
      </div>
    </div>

    <ConfirmDialog
      v-if="confirmSync"
      title="从本地同步"
      message="会用本地文件夹里的 AGENTS.md 覆盖当前内容，未保存的修改会丢失。确定继续？"
      confirm-text="同步"
      @confirm="confirmAndSync"
      @close="confirmSync = false"
    />

    <ConfirmDialog
      v-if="confirmDiscard"
      title="放弃修改"
      message="AGENTS.md 有未保存的修改，确定关闭？"
      confirm-text="放弃"
      @confirm="discardAndClose"
      @close="confirmDiscard = false"
    />

    <Toast :message="toast" />
  </Modal>
</template>

<style scoped>
.ws-agents-preview :deep(h1) {
  font-size: 20px;
  font-weight: 600;
  margin: 0 0 12px;
}

.ws-agents-preview :deep(h2) {
  font-size: 16px;
  font-weight: 600;
  margin: 20px 0 8px;
}

.ws-agents-preview :deep(h3) {
  font-size: 14px;
  font-weight: 600;
  margin: 16px 0 6px;
}

.ws-agents-preview :deep(p),
.ws-agents-preview :deep(li) {
  font-size: 13px;
  line-height: 1.7;
}

.ws-agents-preview :deep(ul),
.ws-agents-preview :deep(ol) {
  padding-left: 20px;
  margin: 6px 0 10px;
}

.ws-agents-preview :deep(code) {
  border-radius: 4px;
  background: rgba(0, 0, 0, 0.06);
  padding: 1px 4px;
  font-size: 12px;
}

.ws-agents-preview :deep(pre) {
  overflow: auto;
  border-radius: 10px;
  background: rgba(0, 0, 0, 0.05);
  padding: 10px;
}

.ws-agents-preview :deep(blockquote) {
  margin: 8px 0;
  border-left: 3px solid rgba(0, 122, 255, 0.35);
  padding-left: 10px;
  color: #6e6e73;
}

</style>
