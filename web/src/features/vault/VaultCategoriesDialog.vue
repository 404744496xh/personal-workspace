<script setup lang="ts">
import { computed, ref } from 'vue'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Modal from '../../shared/components/ui/Modal.vue'
import type { VaultCategory } from './types'

const props = defineProps<{
  categories: VaultCategory[]
  busy: boolean
  error: string
}>()

const emit = defineEmits<{
  save: [categories: VaultCategory[]]
  close: []
}>()

const rows = ref<VaultCategory[]>(props.categories.map((item) => ({ ...item })))
const draft = ref('')
const localError = ref('')
const errorText = computed(() => localError.value || props.error)

function addCategory(): void {
  localError.value = ''
  const name = draft.value.trim()
  if (!name) {
    localError.value = '请输入分类名称'
    return
  }
  if (name.length > 30) {
    localError.value = '分类名称不要超过 30 个字符'
    return
  }
  if (rows.value.some((item) => item.name.toLowerCase() === name.toLowerCase())) {
    localError.value = '分类名称已存在'
    return
  }
  rows.value = [...rows.value, { id: crypto.randomUUID(), name }]
  draft.value = ''
}

function removeCategory(id: string): void {
  rows.value = rows.value.filter((item) => item.id !== id)
}

function save(): void {
  localError.value = ''
  const cleaned = rows.value
    .map((item) => ({ id: item.id, name: item.name.trim() }))
    .filter((item) => item.name.length > 0)
  const names = new Set<string>()
  for (const item of cleaned) {
    if (item.name.length > 30) {
      localError.value = '分类名称不要超过 30 个字符'
      return
    }
    const key = item.name.toLowerCase()
    if (names.has(key)) {
      localError.value = `分类名称重复：${item.name}`
      return
    }
    names.add(key)
  }
  emit('save', cleaned)
}
</script>

<template>
  <Modal title="管理分类" @close="emit('close')">
    <div class="space-y-4">
      <div class="flex gap-2">
        <Input
          v-model="draft"
          placeholder="新分类名称，例如：AI 服务"
          autocomplete="off"
          maxlength="30"
          @keyup.enter="addCategory"
        />
        <Button variant="secondary" :disabled="busy" @click="addCategory">添加</Button>
      </div>

      <div v-if="!rows.length" class="rounded-[10px] border border-dashed border-black/[0.10] px-3 py-4 text-center text-[12px] text-[#52525b] dark:border-white/[0.12] dark:text-[#a1a1a1]">
        还没有分类，添加一个后可在新建条目时选择
      </div>

      <div v-else class="space-y-2">
        <div
          v-for="row in rows"
          :key="row.id"
          class="flex items-center gap-2"
        >
          <Input v-model="row.name" autocomplete="off" maxlength="30" />
          <Button
            variant="ghost"
            size="sm"
            class="shrink-0 !min-h-9 !px-2 !text-[12px]"
            @click="removeCategory(row.id)"
          >删除</Button>
        </div>
      </div>

      <p class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
        删除分类不会删除条目，原先属于它的条目会显示为「未分类」。
      </p>
      <p v-if="errorText" class="text-[12px] text-[#dc2626] dark:text-[#f87171]">{{ errorText }}</p>

      <footer class="flex justify-end gap-2">
        <Button variant="ghost" :disabled="busy" @click="emit('close')">取消</Button>
        <Button variant="primary" :disabled="busy" @click="save">
          {{ busy ? '正在加密保存…' : '保存' }}
        </Button>
      </footer>
    </div>
  </Modal>
</template>
