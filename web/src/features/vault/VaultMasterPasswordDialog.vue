<script setup lang="ts">
import { computed, ref } from 'vue'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Modal from '../../shared/components/ui/Modal.vue'
import { masterPasswordError } from './crypto'

const props = defineProps<{
  busy: boolean
  error: string
}>()

const emit = defineEmits<{
  submit: [current: string, next: string]
  close: []
}>()

const current = ref('')
const next = ref('')
const confirm = ref('')
const localError = ref('')
const errorText = computed(() => localError.value || props.error)

function submit(): void {
  localError.value = ''
  if (!current.value) {
    localError.value = '请输入当前主密码'
    return
  }
  const problem = masterPasswordError(next.value)
  if (problem) {
    localError.value = problem
    return
  }
  if (next.value !== confirm.value) {
    localError.value = '两次输入的新主密码不一致'
    return
  }
  if (next.value === current.value) {
    localError.value = '新主密码不能与当前主密码相同'
    return
  }
  emit('submit', current.value, next.value)
}
</script>

<template>
  <Modal title="更改主密码" @close="emit('close')">
    <div class="space-y-4">
      <p class="text-[13px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
        更改主密码只会重新包裹保险箱密钥，不会重新加密条目。忘记新主密码同样无法找回。
      </p>

      <label class="block">
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">当前主密码</span>
        <Input v-model="current" type="password" autocomplete="off" />
      </label>
      <label class="block">
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">新主密码</span>
        <Input v-model="next" type="password" autocomplete="new-password" placeholder="新主密码" />
      </label>
      <label class="block">
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">确认新主密码</span>
        <Input v-model="confirm" type="password" autocomplete="new-password" @keyup.enter="submit" />
      </label>

      <p v-if="errorText" class="text-[12px] text-[#dc2626] dark:text-[#f87171]">{{ errorText }}</p>

      <footer class="flex justify-end gap-2">
        <Button variant="ghost" :disabled="busy" @click="emit('close')">取消</Button>
        <Button variant="primary" :disabled="busy" @click="submit">
          {{ busy ? '正在更新…' : '确认更改' }}
        </Button>
      </footer>
    </div>
  </Modal>
</template>
