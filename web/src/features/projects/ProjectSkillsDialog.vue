<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { Project } from './types'
import type { SkillSummary } from '../skills/types'
import { listSkills, updateSkillProjects } from '../skills/api'
import { messageOf } from '../../shared/utils'
import Modal from '../../shared/components/ui/Modal.vue'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import { useToast } from '../../shared/lib/toast'
import Toast from '../../shared/components/Toast.vue'
import Checkbox from '../../shared/components/ui/Checkbox.vue'

const props = defineProps<{
  project: Project
  skills: SkillSummary[]
}>()

const emit = defineEmits<{ close: []; changed: [] }>()

const keyword = ref('')
// 内置技能是全局只读的，不参与项目关联，避免勾选后保存报错
const allSkills = ref<SkillSummary[]>(props.skills.filter((skill) => !skill.builtin))
const linked = ref<Set<string>>(new Set(
  props.skills
    .filter((skill) => !skill.builtin && skill.projects.includes(props.project.name))
    .map((skill) => skill.name)
))
const loading = ref(true)
const saving = ref(false)
const error = ref('')

onMounted(async () => {
  try {
    const fresh = (await listSkills()).filter((skill) => !skill.builtin)
    allSkills.value = fresh
    linked.value = new Set(fresh
      .filter((skill) => skill.projects.includes(props.project.name))
      .map((skill) => skill.name))
    emit('changed')
  } catch (err) {
    error.value = messageOf(err)
  } finally {
    loading.value = false
  }
})
const { toast, show } = useToast()

const filtered = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  if (!term) return allSkills.value
  return allSkills.value.filter((skill) =>
    `${skill.title} ${skill.slug} ${skill.description ?? ''}`.toLowerCase().includes(term))
})

const changed = computed(() => allSkills.value.filter((skill) =>
  linked.value.has(skill.name) !== skill.projects.includes(props.project.name)))

function toggle(name: string): void {
  const next = new Set(linked.value)
  if (next.has(name)) next.delete(name)
  else next.add(name)
  linked.value = next
}

async function save(): Promise<void> {
  if (saving.value) return
  saving.value = true
  error.value = ''
  try {
    for (const skill of changed.value) {
      const projects = new Set(skill.projects)
      if (linked.value.has(skill.name)) projects.add(props.project.name)
      else projects.delete(props.project.name)
      await updateSkillProjects(skill.name, [...projects])
    }
    show('已更新项目关联Skill')
    emit('changed')
    emit('close')
  } catch (err) {
    error.value = messageOf(err)
  } finally {
    saving.value = false
  }
}

function fileSize(size: number): string {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}
</script>

<template>
  <Modal :title="`关联Skill · ${project.title}`" size="wide" @close="emit('close')">
    <div class="flex flex-col gap-3">
      <div class="flex flex-wrap items-center gap-2">
        <p class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          勾选要挂到该项目的Skill；一个Skill可以同时关联多个项目
        </p>
        <div class="relative ml-auto min-w-[180px]">
          <Input v-model="keyword" class="ws-search h-9 pl-9" placeholder="搜索Skill" />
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
      </div>

      <p v-if="error" class="rounded-[12px] bg-[#dc2626]/10 px-3 py-2 text-[12px] text-[#b91c1c] dark:text-[#f87171]">
        {{ error }}
      </p>

      <div v-if="loading" class="h-32 animate-pulse rounded-[12px] bg-black/[0.05] dark:bg-white/[0.06]"></div>

      <div v-else-if="!filtered.length" class="rounded-[12px] border border-dashed border-black/[0.10] px-4 py-10 text-center text-[13px] text-[#52525b] dark:border-white/[0.12] dark:text-[#a1a1a1]">
        {{ allSkills.length ? '没有匹配的Skill' : '还没有Skill，先去「Skill」页上传Skill 包' }}
      </div>

      <div v-else class="max-h-[420px] overflow-y-auto rounded-[12px] border border-black/[0.06] dark:border-white/[0.08]">
        <label
          v-for="skill in filtered"
          :key="skill.name"
          class="flex cursor-pointer items-start gap-3 border-b border-black/[0.05] px-4 py-3 transition-colors last:border-b-0 hover:bg-black/[0.03] dark:border-white/[0.06] dark:hover:bg-white/[0.04]"
        >
          <Checkbox
            class="mt-1 h-4 w-4 shrink-0"
            :checked="linked.has(skill.name)"
            @change="toggle(skill.name)"
          />
          <span class="min-w-0 flex-1">
            <span class="flex flex-wrap items-center gap-2">
              <span class="truncate text-[13px] font-medium">{{ skill.title }}</span>
              <code class="rounded bg-black/[0.05] px-1.5 py-0.5 text-[10px] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">{{ skill.slug }}</code>
            </span>
            <span class="mt-0.5 block truncate text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
              {{ skill.description || '未填写描述' }}
            </span>
            <span class="mt-0.5 block text-[11px] text-[#a1a1aa]">
              {{ skill.fileCount }} 个文件 · {{ fileSize(skill.totalSize) }}<template v-if="skill.projects.length && skill.projects.includes(project.name)"> · 已关联</template>
            </span>
          </span>
        </label>
      </div>

      <div class="flex items-center justify-between gap-2">
        <span class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          已选 {{ linked.size }} 个Skill
        </span>
        <div class="flex items-center gap-2">
          <Button variant="ghost" :disabled="saving" @click="emit('close')">取消</Button>
          <Button :disabled="saving || !changed.length" @click="save">
            {{ saving ? '保存中…' : '保存关联' }}
          </Button>
        </div>
      </div>
    </div>
    <Toast :message="toast" />
  </Modal>
</template>
