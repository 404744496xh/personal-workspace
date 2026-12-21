<script setup lang="ts">
import { computed, useAttrs } from 'vue'
import { cn } from '../../lib/utils'

defineOptions({ inheritAttrs: false })

const model = defineModel<string>({ default: '' })
const props = defineProps<{ class?: string }>()
const attrs = useAttrs()

// 浏览器密码管理器会把同表单内密码框前面最近的输入框当作用户名填充。
// 保险箱、API Key 等非登录密码框单独包一层 form 隔离，避免把账号填进设置搜索等其他输入框。
const isPassword = computed(() => attrs.type === 'password')

const classes = computed(() => cn(
  'h-9 w-full rounded-lg border border-black/[0.08] bg-white px-3 text-[14px] text-[#18181b] outline-none transition-[border-color,box-shadow,background-color] duration-200 ease-[var(--ws-ease)] placeholder:text-[#18181b]/35 focus:border-black/20 focus:ring-[3px] focus:ring-black/15 disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:placeholder:text-[#ededed]/30',
  props.class
))
</script>

<template>
  <form v-if="isPassword" style="display: contents" @submit.prevent>
    <input v-model="model" type="password" v-bind="$attrs" :class="classes" />
  </form>
  <input v-else v-model="model" type="text" v-bind="$attrs" :class="classes" />
</template>
