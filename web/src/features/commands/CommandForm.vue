<script setup lang="ts">
import { ref } from 'vue'
import type { Project } from '../projects/types'
import type { QuickCmd, QuickCmdPayload } from './types'
import Modal from '../../shared/components/ui/Modal.vue'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Select from '../../shared/components/ui/Select.vue'
import ModuleCombobox from '../../shared/components/ModuleCombobox.vue'
import Textarea from '../../shared/components/ui/Textarea.vue'

const props = defineProps<{
  command: QuickCmd | null
  defaultProject?: string
  categories: string[]
  projects: Project[]
  saving: boolean
}>()

const emit = defineEmits<{
  save: [payload: QuickCmdPayload]
  close: []
}>()

const title = ref(props.command?.title ?? '')
const category = ref(props.command?.category ?? '')
const initialProject = props.command?.project ?? props.defaultProject ?? ''
const project = ref(
  initialProject && props.projects.some((item) => item.name === initialProject)
    ? initialProject : '')
const commandText = ref(props.command?.command ?? '')
const note = ref(props.command?.note ?? '')
const localError = ref('')

function close(): void {
  if (!props.saving) emit('close')
}

function submit(): void {
  const titleValue = title.value.trim()
  const commandValue = commandText.value.trim()
  if (!titleValue) {
    localError.value = '请输入命令名称'
    return
  }
  if (!commandValue) {
    localError.value = '请输入命令内容'
    return
  }
  localError.value = ''
  emit('save', {
    title: titleValue,
    command: commandValue,
    category: category.value.trim() || null,
    project: project.value || null,
    note: note.value.trim() || null,
    tags: props.command?.tags ?? []
  })
}
</script>

<template>
  <Modal :title="command ? '编辑命令' : '新建命令'" @close="close">
    <form class="ws-form flex flex-col gap-4" @submit.prevent="submit">
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label class="ws-field flex flex-col gap-1.5">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">名称</span>
          <Input v-model="title" autofocus maxlength="200" autocomplete="off" placeholder="如：查看端口占用" />
        </label>
        <label class="ws-field flex flex-col gap-1.5">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">分类</span>
          <ModuleCombobox
            v-model="category"
            :options="categories"
            :maxlength="32"
            allow-empty
            empty-label="不设置分类"
            custom-prefix="新建分类"
            placeholder="如：Linux"
            aria-label="分类"
          />
        </label>
      </div>

      <label class="ws-field flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">关联项目（可选）</span>
        <Select v-model="project" aria-label="关联项目">
          <option value="">不关联（通用命令）</option>
          <option v-for="item in projects" :key="item.name" :value="item.name">{{ item.title }}</option>
        </Select>
        <span class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          关联后默认不在命令列表显示；在命令页选中该项目即可看到。
        </span>
      </label>

      <label class="ws-field flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">命令</span>
        <Textarea
          v-model="commandText"
          class="font-mono text-[13px]"
          rows="6"
          maxlength="5000"
          placeholder="ss -lntp"
        ></Textarea>
      </label>

      <label class="ws-field flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">备注</span>
        <Textarea v-model="note" rows="3" maxlength="2000" placeholder="使用场景、参数说明"></Textarea>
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
  </Modal>
</template>
