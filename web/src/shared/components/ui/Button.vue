<script setup lang="ts">
import { computed } from 'vue'
import { cva, type VariantProps } from 'class-variance-authority'
import { cn } from '../../lib/utils'

const variants = cva(
  'inline-flex h-9 select-none items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-3.5 text-[13px] font-medium leading-none transition-[background-color,color,opacity,transform] duration-200 ease-[var(--ws-ease)] active:scale-[0.98] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 disabled:pointer-events-none disabled:opacity-40',
  {
    variants: {
      variant: {
        primary:
          'bg-[#18181b] text-white hover:bg-[#27272a] active:bg-[#3f3f46] dark:bg-[#ededed] dark:text-[#0a0a0a] dark:hover:bg-[#d4d4d8] dark:active:bg-[#d4d4d8]',
        secondary:
          'bg-black/[0.05] text-[#18181b] hover:bg-black/[0.08] dark:bg-white/[0.08] dark:text-[#ededed] dark:hover:bg-white/[0.13]',
        ghost:
          'bg-transparent text-[#52525b] hover:bg-black/[0.05] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]',
        danger: 'bg-[#dc2626] text-white hover:bg-[#F0332A]'
      },
      size: {
        default: 'min-h-11 px-4',
        sm: 'min-h-11 px-3 text-[12px]',
        icon: 'h-11 w-11 min-h-11 p-0'
      }
    },
    defaultVariants: {
      variant: 'secondary',
      size: 'default'
    }
  }
)

type ButtonVariant = VariantProps<typeof variants>

const props = withDefaults(defineProps<{
  variant?: ButtonVariant['variant']
  size?: ButtonVariant['size']
  class?: string
  type?: 'button' | 'submit' | 'reset'
}>(), {
  variant: 'secondary',
  size: 'default',
  type: 'button'
})

const classes = computed(() => cn(variants({ variant: props.variant, size: props.size }), props.class))
</script>

<template>
  <button :type="type" :class="classes">
    <slot />
  </button>
</template>
