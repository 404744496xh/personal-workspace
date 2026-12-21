<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ApiError } from '../../shared/api'
import { listProjects } from '../projects/api'
import type { Project } from '../projects/types'
import ProjectWikiDialog from './ProjectWikiDialog.vue'

const params = new URLSearchParams(window.location.search)
const wikiKey = params.get('wiki') ?? ''
const project = ref<Project | null>(null)
const loading = ref(true)
const error = ref('')

function goLogin(): void {
  const next = `/workspace${window.location.search}`
  window.location.href = `/login?next=${encodeURIComponent(next)}`
}

onMounted(async () => {
  try {
    const projects = await listProjects()
    project.value = projects.find((item) => item.name === wikiKey || item.title === wikiKey) ?? null
    if (!project.value) error.value = '找不到这个项目，可能已被删除'
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      goLogin()
      return
    }
    error.value = err instanceof Error ? err.message : '加载项目失败'
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="flex h-screen w-full flex-col overflow-hidden bg-[#fafafa] text-[#18181b] dark:bg-[#0a0a0a] dark:text-[#ededed]">
    <ProjectWikiDialog
      v-if="project"
      :project="project"
      standalone
      @unauthorized="goLogin"
    />
    <div v-else class="flex flex-1 flex-col items-center justify-center gap-3 px-6 text-center">
      <p v-if="loading" class="text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
        加载项目 Wiki…
      </p>
      <template v-else>
        <p class="text-[14px] font-semibold">{{ error || '无法打开项目 Wiki' }}</p>
        <a
          class="text-[12px] text-[#52525b] underline underline-offset-2 hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]"
          href="/workspace"
        >回到工作台</a>
      </template>
    </div>
  </div>
</template>
