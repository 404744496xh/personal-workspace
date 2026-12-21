<script setup lang="ts">
import { ref } from 'vue'
import Button from '../../shared/components/ui/Button.vue'
import Modal from '../../shared/components/ui/Modal.vue'
import Textarea from '../../shared/components/ui/Textarea.vue'
import { messageOf } from '../../shared/utils'
import { parseCurl, type ParsedCurl } from './curl'

const emit = defineEmits<{
  parsed: [data: ParsedCurl]
  close: []
}>()

const input = ref('')
const error = ref('')

function submit(): void {
  error.value = ''
  if (!input.value.trim()) {
    error.value = '请粘贴 cURL 命令'
    return
  }
  try {
    const parsed = parseCurl(input.value)
    emit('parsed', parsed)
  } catch (err) {
    error.value = messageOf(err)
  }
}
</script>

<template>
  <Modal title="导入 cURL" @close="emit('close')">
    <form class="ws-form flex flex-col gap-4" @submit.prevent="submit">
      <p class="text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
        粘贴浏览器 DevTools 或日志里的 cURL，会解析方法、URL、查询参数、请求头、JSON / 表单请求体和 Bearer / Basic 认证并填到编辑器；文件字段只需再选择对应文件。
      </p>
      <Textarea
        v-model="input"
        rows="10"
        class="ws-curl-input font-mono text-[12px]"
        placeholder="curl 'https://api.example.com/users?page=1' -H 'Authorization: Bearer token'"
        aria-label="cURL 命令"
        spellcheck="false"
      />
      <p
        v-if="error"
        class="ws-form-error rounded-lg bg-[#dc2626]/[0.08] px-3 py-2 text-[12px] text-[#dc2626]"
        role="alert"
      >{{ error }}</p>
      <footer class="ws-modal-footer mt-1 flex justify-end gap-2">
        <Button type="button" variant="ghost" @click="emit('close')">取消</Button>
        <Button type="submit" variant="primary" :disabled="!input.trim()">导入到编辑器</Button>
      </footer>
    </form>
  </Modal>
</template>
