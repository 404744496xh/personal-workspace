<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Project, Skill, SkillPayload } from '../types'
import { formatDateTime } from '../utils'
import { skillFileUrl, skillZipUrl } from '../api'
import Button from './ui/Button.vue'
import Input from './ui/Input.vue'

const props = defineProps<{
  skill: Skill
  projects: Project[]
  saving: boolean
  persist: (payload: SkillPayload) => Promise<boolean>
}>()

const emit = defineEmits<{ close: [] }>()

const title = ref(props.skill.title)
const slug = ref(props.skill.slug)
const description = ref(props.skill.description ?? '')
const content = ref(props.skill.content ?? '')
const tagsText = ref(props.skill.tags.join('、'))
const selectedProjects = ref<Set<string>>(new Set(props.skill.projects))
const error = ref('')
const activeFile = ref<string | null>(null)

const active = computed(() => props.skill.files.find((file) => file.path === activeFile.value) ?? null)

function toggleProject(name: string): void {
  const next = new Set(selectedProjects.value)
  if (next.has(name)) next.delete(name)
  else next.add(name)
  selectedProjects.value = next
}

function tagsOf(): string[] {
  return tagsText.value
    .split(/[,，、\n]/)
    .map((item) => item.trim())
    .filter(Boolean)
    .slice(0, 20)
}

async function save(): Promise<void> {
  error.value = ''
  if (!title.value.trim()) {
    error.value = '请输入Skill 名称'
    return
  }
  if (!/^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$/.test(slug.value.trim())) {
    error.value = 'slug 只能使用小写字母、数字和连字符'
    return
  }
  const ok = await props.persist({
    title: title.value.trim(),
    slug: slug.value.trim(),
    description: description.value.trim(),
    content: content.value,
    projects: [...selectedProjects.value],
    tags: tagsOf()
  })
  if (ok) emit('close')
}

function fileSize(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}
</script>

<template>
  <div class="ws-skill-editor">
    <header class="mb-4 flex flex-wrap items-center gap-2">
      <Button variant="ghost" size="sm" @click="emit('close')">‹ 返回</Button>
      <div class="min-w-0">
        <h2 class="truncate text-[18px] font-semibold tracking-[-0.01em]">{{ title || 'Skill' }}</h2>
        <p class="text-[11px] text-[#6e6e73] dark:text-[#98989d]">
          {{ skill.slug }} · 更新于 {{ formatDateTime(skill.updatedAt) }}
        </p>
      </div>
      <div class="ml-auto flex items-center gap-2">
        <a
          :href="skillZipUrl(skill.name)"
          class="ws-skill-download inline-flex min-h-8 items-center rounded-full bg-black/[0.04] px-3 text-[12px] font-medium text-[#6e6e73] transition-colors hover:bg-black/[0.07] dark:bg-white/[0.06] dark:text-[#98989d] dark:hover:bg-white/[0.10]"
        >下载 zip</a>
        <Button :disabled="saving" @click="save">{{ saving ? '保存中…' : '保存' }}</Button>
      </div>
    </header>

    <p v-if="error" class="mb-3 rounded-[12px] bg-[#FF3B30]/10 px-3 py-2 text-[12px] text-[#D70015] dark:text-[#FF6961]">
      {{ error }}
    </p>

    <div class="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
      <section class="rounded-[18px] border border-white/20 bg-white/[0.72] p-4 backdrop-blur-xl dark:border-white/[0.08] dark:bg-[#1c1c1e]/70">
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label class="flex flex-col gap-1">
            <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">名称</span>
            <Input v-model="title" placeholder="Skill 名称" />
          </label>
          <label class="flex flex-col gap-1">
            <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">slug</span>
            <Input v-model="slug" placeholder="kebab-case" />
          </label>
        </div>
        <label class="mt-3 flex flex-col gap-1">
          <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">何时使用</span>
          <Input v-model="description" placeholder="一句话说明触发场景" />
        </label>
        <label class="mt-3 flex flex-col gap-1">
          <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">SKILL.md</span>
          <textarea
            v-model="content"
            spellcheck="false"
            class="ws-skill-content min-h-[420px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12.5px] leading-relaxed outline-none focus:border-[#007AFF]/50 focus:ring-[3px] focus:ring-[#007AFF]/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
          ></textarea>
        </label>
        <label class="mt-3 flex flex-col gap-1">
          <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">标记</span>
          <Input v-model="tagsText" placeholder="用逗号分隔，最多 20 个" />
        </label>
      </section>

      <aside class="flex flex-col gap-4">
        <section class="rounded-[18px] border border-white/20 bg-white/[0.72] p-4 backdrop-blur-xl dark:border-white/[0.08] dark:bg-[#1c1c1e]/70">
          <h3 class="text-[13px] font-semibold">关联项目</h3>
          <div v-if="projects.length" class="mt-2 flex flex-wrap gap-1.5">
            <button
              v-for="project in projects"
              :key="project.name"
              type="button"
              class="rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors"
              :class="selectedProjects.has(project.name)
                ? 'bg-[#007AFF] text-white dark:bg-[#0A84FF]'
                : 'bg-black/[0.04] text-[#6e6e73] hover:bg-black/[0.07] dark:bg-white/[0.06] dark:text-[#98989d]'"
              @click="toggleProject(project.name)"
            >{{ project.title }}</button>
          </div>
          <p v-else class="mt-2 text-[12px] text-[#6e6e73] dark:text-[#98989d]">还没有项目</p>
        </section>

        <section class="rounded-[18px] border border-white/20 bg-white/[0.72] p-4 backdrop-blur-xl dark:border-white/[0.08] dark:bg-[#1c1c1e]/70">
          <h3 class="text-[13px] font-semibold">文件（{{ skill.files.length }}）</h3>
          <p v-if="!skill.files.length" class="mt-2 text-[12px] text-[#6e6e73] dark:text-[#98989d]">只有 SKILL.md</p>
          <div v-else class="mt-2 flex flex-col gap-1">
            <button
              v-for="file in skill.files"
              :key="file.path"
              type="button"
              class="flex items-center gap-2 rounded-[8px] px-2 py-1.5 text-left text-[12px] transition-colors"
              :class="activeFile === file.path
                ? 'bg-[#007AFF]/10 text-[#0062CC] dark:text-[#64B5FF]'
                : 'hover:bg-black/[0.04] dark:hover:bg-white/[0.06]'"
              @click="activeFile = activeFile === file.path ? null : file.path"
            >
              <span class="min-w-0 flex-1 truncate">{{ file.path }}</span>
              <span class="shrink-0 text-[10px] text-[#8e8e93]">{{ fileSize(file.size) }}</span>
            </button>
          </div>
          <div v-if="active" class="mt-2">
            <pre
              v-if="active.text"
              class="max-h-[320px] overflow-auto rounded-[10px] bg-black/[0.04] p-2 font-mono text-[11px] leading-relaxed dark:bg-white/[0.06]"
            >{{ active.content }}</pre>
            <a
              v-else
              :href="skillFileUrl(skill.name, active.path)"
              class="text-[12px] font-medium text-[#007AFF] hover:underline dark:text-[#64B5FF]"
            >下载 {{ active.path }}</a>
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>
