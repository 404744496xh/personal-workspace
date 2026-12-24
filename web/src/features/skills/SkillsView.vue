<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ApiError } from '../../shared/api'
import { deleteSkill, getSkill, importSkillZip, listSkills, updateSkill } from './api'
import { listProjects } from '../projects/api'
import type { Project } from '../projects/types'
import type { Skill, SkillPayload, SkillSummary } from './types'
import { copyText, formatDateTime, messageOf } from '../../shared/utils'
import { readCache, writeCache } from '../../shared/cache'
import { useToast } from '../../shared/lib/toast'
import { useContextMenu } from '../../shared/contextMenu'
import type { ContextMenuItem } from '../../shared/contextMenu'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Select from '../../shared/components/ui/Select.vue'
import SkillEditor from './SkillEditor.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import ContextMenu from '../../shared/components/ContextMenu.vue'
import Toast from '../../shared/components/Toast.vue'
import Checkbox from '../../shared/components/ui/Checkbox.vue'

const emit = defineEmits<{ unauthorized: [] }>()

const cachedProjects = readCache<Project[]>('projects')
const skills = ref<SkillSummary[]>([])
const projects = ref<Project[]>(cachedProjects ?? [])
const loading = ref(true)
const error = ref('')
const keyword = ref('')
const projectFilter = ref('')
const uploading = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const overwrite = ref(false)
const pendingDelete = ref<SkillSummary | null>(null)
const editorOpen = ref(false)
const editing = ref<Skill | null>(null)
const saving = ref(false)
const { toast, show } = useToast()
const { menu: contextMenu, open: openContextMenu } = useContextMenu()

const filtered = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  return skills.value
    .filter((skill) => {
      if (projectFilter.value === '__none__') {
        return skill.projects.length === 0
      }
      if (projectFilter.value) return skill.projects.includes(projectFilter.value)
      return true
    })
    .filter((skill) => {
      if (!term) return true
      return `${skill.title} ${skill.slug} ${skill.description ?? ''}`
        .toLowerCase().includes(term)
    })
    .sort((left, right) => (right.updatedAt ?? '').localeCompare(left.updatedAt ?? ''))
})

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  show(messageOf(err))
}

async function load(): Promise<void> {
  loading.value = skills.value.length === 0
  error.value = ''
  try {
    const [skillList, projectList] = await Promise.all([
      listSkills(),
      projects.value.length ? Promise.resolve(projects.value) : listProjects()
    ])
    skills.value = skillList
    projects.value = projectList
    writeCache('projects', projectList)
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    error.value = messageOf(err)
  } finally {
    loading.value = false
  }
}

function chooseFile(): void {
  fileInput.value?.click()
}

async function onFileChange(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  await upload(file)
}

async function upload(file: File): Promise<void> {
  if (uploading.value) return
  uploading.value = true
  try {
    const result = await importSkillZip(file, overwrite.value)
    await load()
    const imported = result.imported.length
    const skipped = result.skipped.length
    if (imported && skipped) {
      show(`导入 ${imported} 个，跳过 ${skipped} 个同名Skill`)
    } else if (imported) {
      show(`导入 ${imported} 个Skill`)
    } else if (skipped) {
      show(`已跳过 ${skipped} 个同名Skill`)
    } else {
      show('没有可导入的Skill')
    }
  } catch (err) {
    handleError(err)
  } finally {
    uploading.value = false
  }
}

async function openSkill(skill: SkillSummary): Promise<void> {
  try {
    editing.value = await getSkill(skill.name)
    editorOpen.value = true
  } catch (err) {
    handleError(err)
  }
}

async function persist(payload: SkillPayload): Promise<boolean> {
  const skill = editing.value
  if (!skill || saving.value) return false
  saving.value = true
  try {
    const updated = await updateSkill(skill.name, payload)
    editing.value = updated
    skills.value = skills.value.map((item) => item.name === updated.name
      ? {
          ...item,
          title: updated.title,
          slug: updated.slug,
          description: updated.description,
          projects: updated.projects,
          tags: updated.tags,
          updatedAt: updated.updatedAt
        }
      : item)
    show('已保存Skill')
    return true
  } catch (err) {
    handleError(err)
    return false
  } finally {
    saving.value = false
  }
}

async function removeConfirmed(): Promise<void> {
  const skill = pendingDelete.value
  if (!skill) return
  pendingDelete.value = null
  try {
    await deleteSkill(skill.name)
    skills.value = skills.value.filter((item) => item.name !== skill.name)
    if (editing.value?.name === skill.name) {
      editorOpen.value = false
      editing.value = null
    }
    show('已删除Skill')
  } catch (err) {
    handleError(err)
  }
}

function copySkillText(text: string, success: string): void {
  void copyText(text).then((ok) => show(ok ? success : '复制失败'))
}

function openSkillMenu(event: MouseEvent, skill: SkillSummary): void {
  const items: ContextMenuItem[] = [
    { label: '打开', icon: 'edit', onSelect: () => void openSkill(skill) },
    { label: '复制标题', icon: 'title', onSelect: () => copySkillText(skill.title, '已复制标题') },
    { label: '复制 slug', icon: 'copy', onSelect: () => copySkillText(skill.slug, '已复制 slug') }
  ]
  if (skill.description) {
    items.push({ label: '复制描述', icon: 'text', onSelect: () => copySkillText(skill.description ?? '', '已复制描述') })
  }
  if (!skill.builtin) {
    items.push(
      { divider: true, label: '' },
      { label: '删除Skill', icon: 'trash', danger: true, onSelect: () => { pendingDelete.value = skill } }
    )
  }
  openContextMenu(event, items)
}

function projectTitle(name: string): string {
  return projects.value.find((project) => project.name === name)?.title ?? name
}

function fileSize(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

onMounted(load)
</script>

<template>
  <div class="ws-skills">
    <template v-if="!editorOpen">
      <div class="ws-toolbar mb-4 flex flex-wrap items-center gap-2">
        <div class="relative min-w-[180px] flex-1 sm:max-w-[320px]">
          <Input v-model="keyword" class="ws-search pl-10" placeholder="搜索Skill 名称、slug 或描述" />
          <svg
            class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" />
            <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
          </svg>
        </div>
        <Select v-model="projectFilter" class="w-[180px]" aria-label="按项目筛选">
          <option value="">全部项目</option>
          <option value="__none__">未关联</option>
          <option v-for="project in projects" :key="project.name" :value="project.name">
            {{ project.title }}
          </option>
        </Select>
        <div class="ml-auto flex flex-wrap items-center gap-2">
          <input
            ref="fileInput"
            type="file"
            accept=".zip,application/zip"
            class="hidden"
            @change="onFileChange"
          />
          <label class="flex items-center gap-1.5 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
            <Checkbox v-model="overwrite" class="h-3.5 w-3.5" />
            覆盖同名
          </label>
          <Button :disabled="uploading" @click="chooseFile">
            {{ uploading ? '导入中…' : '上传Skill 包' }}
          </Button>
          <Button variant="ghost" size="sm" :disabled="loading" @click="load">刷新</Button>
        </div>
      </div>

      <section
        v-if="error"
        class="ws-state flex flex-col items-center gap-2 rounded-xl border border-black/[0.08] bg-white px-6 py-12 text-center dark:border-white/[0.08] dark:bg-[#111111]"
      >
        <p class="text-[15px] font-semibold">加载失败</p>
        <p class="text-[13px] text-[#52525b] dark:text-[#a1a1a1]">{{ error }}</p>
        <Button class="mt-2" @click="load">重试</Button>
      </section>

      <div v-else-if="loading" class="ws-skeleton grid grid-cols-1 gap-4 md:grid-cols-2">
        <div class="h-32 animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"></div>
        <div class="h-32 animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"></div>
      </div>

      <section
        v-else-if="!filtered.length"
        class="ws-state flex flex-col items-center gap-2 rounded-xl border border-black/[0.08] bg-white px-6 py-12 text-center dark:border-white/[0.08] dark:bg-[#111111]/50"
      >
        <p class="text-[15px] font-semibold">{{ skills.length ? '没有匹配的Skill' : '还没有Skill' }}</p>
        <p class="text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
          {{ skills.length ? '换个关键词或项目试试' : '点「上传Skill 包」导入包含 SKILL.md 的 zip' }}
        </p>
        <Button v-if="skills.length" class="mt-2" @click="keyword = ''; projectFilter = ''">清除筛选</Button>
      </section>

      <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-2">
        <article
          v-for="skill in filtered"
          :key="skill.name"
          class="ws-skill-card group relative cursor-pointer rounded-xl border border-black/[0.08] bg-white p-5 shadow-[0_1px_2px_rgba(0,0,0,0.04)] transition-colors duration-200 ease-[var(--ws-ease)] hover:bg-white dark:border-white/[0.08] dark:bg-[#111111] dark:hover:bg-[#111111]/85"
          :aria-label="`打开Skill ${skill.title}`"
          @click="void openSkill(skill)"
          @contextmenu.prevent.stop="openSkillMenu($event, skill)"
        >
          <div class="flex flex-wrap items-center gap-2 pr-8">
            <span class="inline-flex items-center gap-1 rounded-full bg-black/[0.06] px-2 py-0.5 text-[10px] font-medium text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]">
              <i class="h-1.5 w-1.5 rounded-full bg-[#18181b] dark:bg-[#ededed]" aria-hidden="true"></i>
              {{ skill.slug }}
            </span>
            <span
              v-if="skill.builtin"
              class="rounded-full bg-[#2563eb]/[0.10] px-2 py-0.5 text-[10px] font-medium text-[#1d4ed8] dark:bg-[#3b82f6]/[0.16] dark:text-[#93c5fd]"
            >内置</span>
            <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
              {{ skill.fileCount }} 个文件 · {{ fileSize(skill.totalSize) }} · {{ formatDateTime(skill.updatedAt) }}
            </span>
          </div>
          <button
            v-if="!skill.builtin"
            type="button"
            class="ws-skill-delete absolute right-3 top-3 inline-flex h-8 w-8 items-center justify-center rounded-full text-[#52525b] opacity-100 transition-opacity duration-150 hover:bg-[#dc2626]/10 hover:text-[#b91c1c] focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#dc2626]/30 md:opacity-0 md:group-hover:opacity-100 dark:text-[#a1a1a1] dark:hover:bg-[#dc2626]/15 dark:hover:text-[#f87171]"
            :aria-label="`删除Skill ${skill.title}`"
            title="删除Skill"
            @click.stop="pendingDelete = skill"
          >
            <svg viewBox="0 0 16 16" class="h-4 w-4" fill="none" aria-hidden="true">
              <path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.6 8h5.8l.6-8" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>
          <h4 class="mt-2 truncate text-[15px] font-semibold">{{ skill.title }}</h4>
          <p class="mt-1 line-clamp-2 min-h-[40px] text-[13px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
            {{ skill.description || '未填写描述' }}
          </p>
          <div v-if="skill.projects.length" class="mt-3 flex flex-wrap gap-1">
            <span
              v-for="name in skill.projects"
              :key="name"
              class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[10px] font-medium text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
            >{{ projectTitle(name) }}</span>
          </div>
          <p v-else class="mt-3 text-[11px] text-[#a1a1aa]">未关联项目</p>
        </article>
      </div>
    </template>

    <SkillEditor
      v-else-if="editing"
      :skill="editing"
      :projects="projects"
      :saving="saving"
      :persist="persist"
      @close="editorOpen = false; editing = null"
    />

    <ConfirmDialog
      v-if="pendingDelete"
      title="删除Skill"
      :message="`确定删除《${pendingDelete.title}》？删除后不可恢复。`"
      confirm-text="删除"
      @confirm="removeConfirmed"
      @close="pendingDelete = null"
    />

    <ContextMenu
      v-if="contextMenu.open"
      :x="contextMenu.x"
      :y="contextMenu.y"
      :items="contextMenu.items"
      @close="contextMenu.open = false"
    />

    <Toast :message="toast" />
  </div>
</template>
