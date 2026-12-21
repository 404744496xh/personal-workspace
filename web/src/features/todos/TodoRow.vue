<script setup lang="ts">
import { computed } from 'vue'
import type { Todo } from './types'
import type { ProjectStatus } from '../projects/projectStatus'
import { projectStatusMeta } from '../projects/projectStatus'
import { recurrenceLabel } from './recurrence'
import { formatDateTime, priorityClass, priorityLabel, todayString } from '../../shared/utils'
import Button from '../../shared/components/ui/Button.vue'

const props = defineProps<{
  todo: Todo
  selecting: boolean
  selected: boolean
  busy: boolean
  bulkBusy: boolean
  noteBusy: boolean
  scope?: string
  projectStatus?: ProjectStatus | null
  focused?: boolean
}>()

const statusMeta = computed(() => (props.projectStatus ? projectStatusMeta(props.projectStatus) : null))
const repeatLabel = computed(() => recurrenceLabel(props.todo.recurrence))

const emit = defineEmits<{
  select: []
  toggle: []
  edit: []
  createNote: []
  relatedNotes: []
  dismiss: []
  remove: []
  filter: []
  menu: [event: MouseEvent]
  pin: []
}>()

function isOverdue(): boolean {
  return Boolean(props.todo.dueDate && !props.todo.completed && !props.todo.dismissed
    && props.todo.dueDate < todayString())
}

function isDueToday(): boolean {
  return Boolean(props.todo.dueDate && !props.todo.completed && !props.todo.dismissed
    && props.todo.dueDate === todayString())
}
</script>

<template>
  <article
    class="ws-todo group flex items-start gap-1 rounded-xl px-1 transition-colors duration-200 ease-[var(--ws-ease)] hover:bg-black/[0.03] dark:hover:bg-white/[0.04]"
    :data-todo-name="todo.name"
    :class="{
      done: todo.completed,
      dismissed: todo.dismissed,
      'bg-black/[0.04] dark:bg-[#ededed]/[0.10]': selecting && selected,
      'ws-todo-focus !bg-black/[0.05] dark:!bg-[#ededed]/[0.14]': focused && !(selecting && selected)
    }"
  >
    <label
      v-if="selecting"
      class="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center"
    >
      <input
        class="ws-select h-5 w-5 accent-[#18181b]"
        type="checkbox"
        :checked="selected"
        :disabled="bulkBusy"
        :aria-label="`选择 ${todo.title}`"
        @change="emit('select')"
      />
    </label>
    <label
      v-else
      class="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center"
    >
      <input
        class="ws-check h-5 w-5 accent-[#18181b]"
        type="checkbox"
        :checked="todo.completed"
        :disabled="busy || bulkBusy"
        :aria-label="`标记 ${todo.title} 完成`"
        @change="emit('toggle')"
      />
    </label>
    <div
      class="ws-todo-body min-w-0 flex-1 cursor-pointer py-2.5"
      @click="selecting ? emit('select') : emit('edit')"
    >
      <div class="ws-todo-top flex items-center gap-2">
        <h4
          class="min-w-0 flex-1 truncate text-[14px]"
          :class="todo.completed
            ? 'text-[#18181b]/45 dark:text-[#ededed]/40'
            : todo.dismissed
              ? 'text-[#18181b]/60 dark:text-[#ededed]/55'
              : 'text-[#18181b] dark:text-[#ededed]'"
        >{{ todo.title }}</h4>
        <span
          v-if="todo.pinned"
          class="ws-pinned-tag shrink-0 text-[#18181b] dark:text-[#ededed]"
          title="今日聚焦"
          aria-label="今日聚焦"
        >
          <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
            <path d="M8 2.5l1.7 3.4 3.8.6-2.7 2.6.6 3.7L8 11.1l-3.4 1.7.6-3.7L2.5 6.5l3.8-.6z" />
          </svg>
        </span>
        <span
          v-if="todo.dismissed"
          class="ws-dismissed-icon inline-flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-[5px] bg-black/[0.05] text-[#a1a1aa] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
          title="不用处理"
          aria-label="不用处理"
          role="img"
        >
          <svg class="h-3 w-3" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path
              d="M2.5 4h11v2.2h-11zM3.7 6.2V13h8.6V6.2M6.3 9h3.4"
              stroke="currentColor"
              stroke-width="1.3"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </span>
        <span
          class="ws-prio inline-flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-[5px] text-[11px] font-medium leading-none tabular-nums"
          :class="priorityClass(todo.priority)"
        >{{ priorityLabel(todo.priority) }}</span>
      </div>
      <p
        v-if="todo.detail"
        class="ws-todo-detail line-clamp-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]"
      >{{ todo.detail }}</p>
      <div
        v-if="scope || todo.reporter || todo.dueDate || todo.completedAt || todo.createdAt || todo.source === 'AGENT'"
        class="ws-meta mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] tabular-nums text-[#52525b] dark:text-[#a1a1a1]"
      >
        <button
          v-if="scope"
          type="button"
          class="ws-todo-scope text-left transition-colors duration-150 hover:text-[#18181b] hover:underline hover:underline-offset-2 dark:hover:text-[#ededed]"
          title="按该项目和标签筛选"
          @click.stop="emit('filter')"
        >{{ scope }}</button>
        <span
          v-if="statusMeta"
          class="ws-todo-project-status inline-flex items-center gap-1"
          :title="todo.projectStatus ? '该待办创建时记录的项目状态' : '该待办未记录创建时状态，显示项目当前状态'"
        >
          <span class="h-1.5 w-1.5 rounded-full" :class="statusMeta.dot" aria-hidden="true"></span>
          项目状态 {{ statusMeta.label }}
        </span>
        <span
          v-if="todo.source === 'AGENT'"
          class="ws-agent-tag inline-flex items-center gap-1 rounded-full bg-[#5E5CE6]/[0.10] px-1.5 py-[1px] text-[10px] font-medium text-[#5E5CE6] dark:bg-[#7D7AFF]/[0.18] dark:text-[#A5A2FF]"
          title="由 AI Agent 自动记录"
        >
          <svg class="h-2.5 w-2.5" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
            <path d="M8 1.8l1.2 3.2 3.2 1.2-3.2 1.2L8 10.6 6.8 7.4 3.6 6.2l3.2-1.2z" />
            <path d="M12.6 10.2l.6 1.6 1.6.6-1.6.6-.6 1.6-.6-1.6-1.6-.6 1.6-.6z" opacity=".7" />
          </svg>
          Agent 记录
        </span>
        <span v-if="todo.reporter" class="ws-reporter">姓名 {{ todo.reporter }}</span>
        <span
          v-if="todo.dueDate"
          class="ws-due"
          :class="isOverdue() ? 'text-[#dc2626]' : isDueToday() ? 'text-[#d97706]' : ''"
          :title="isOverdue() ? '已逾期' : isDueToday() ? '今天到期' : '截止日期'"
        >{{ todo.dueDate }}</span>
        <span
          v-if="repeatLabel && repeatLabel !== '不重复'"
          class="ws-repeat inline-flex items-center gap-1"
          :title="`重复规则：${repeatLabel}`"
        >
          <svg class="h-3 w-3" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M12.5 5.5A5 5 0 003.5 8M3.5 10.5a5 5 0 009 .5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
            <path d="M12.5 2.8v2.7h-2.7M3.5 13.2v-2.7h2.7" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
          {{ repeatLabel }}
        </span>
        <span v-if="todo.completedAt" class="ws-completed-at">
          完成于 {{ formatDateTime(todo.completedAt) }}
        </span>
        <span v-if="todo.createdAt" class="ws-created-at">
          创建于 {{ formatDateTime(todo.createdAt) }}
        </span>
      </div>
    </div>
    <div
      class="ws-todo-actions flex shrink-0 items-center self-center transition-opacity duration-200 ease-[var(--ws-ease)] lg:opacity-0 lg:group-hover:opacity-100 lg:group-focus-within:opacity-100"
    >
      <div class="hidden items-center sm:flex">
      <Button
        variant="ghost"
        size="icon"
        :class="todo.pinned ? 'text-[#18181b] dark:text-[#ededed]' : ''"
        :aria-label="todo.pinned ? `取消 ${todo.title} 的今日聚焦` : `将 ${todo.title} 加入今日聚焦`"
        :title="todo.pinned ? '取消聚焦' : '今日聚焦'"
        @click="emit('pin')"
      >
        <svg
          class="h-4 w-4"
          viewBox="0 0 16 16"
          :fill="todo.pinned ? 'currentColor' : 'none'"
          stroke="currentColor"
          stroke-width="1.3"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <path d="M8 2.5l1.7 3.4 3.8.6-2.7 2.6.6 3.7L8 11.1l-3.4 1.7.6-3.7L2.5 6.5l3.8-.6z" />
        </svg>
      </Button>
      <Button
        variant="ghost"
        size="icon"
        :aria-label="`为 ${todo.title} 新建文档`"
        title="新建文档"
        @click="emit('createNote')"
      >
        <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path
            d="M3.5 2.5h7a1 1 0 011 1v9a1 1 0 01-1 1h-7a1 1 0 01-1-1v-9a1 1 0 011-1z"
            stroke="currentColor"
            stroke-width="1.4"
          />
          <path d="M7 5.5v5M4.5 8h5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
        </svg>
      </Button>
      <Button
        variant="ghost"
        size="icon"
        :disabled="noteBusy"
        :aria-label="`查看 ${todo.title} 的关联文档`"
        title="查看关联文档"
        @click="emit('relatedNotes')"
      >
        <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path
            d="M3.5 2.5h7a1 1 0 011 1v9a1 1 0 01-1 1h-7a1 1 0 01-1-1v-9a1 1 0 011-1z"
            stroke="currentColor"
            stroke-width="1.4"
          />
          <path d="M5.5 5h4M5.5 7.5h4M5.5 10h2.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
        </svg>
      </Button>
      <Button
        variant="ghost"
        size="icon"
        :disabled="busy"
        :aria-label="todo.dismissed
          ? `恢复 ${todo.title} 到待办`
          : `将 ${todo.title} 标记为不用处理`"
        :title="todo.dismissed ? '恢复到待办' : '不用处理'"
        @click="emit('dismiss')"
      >
        <svg v-if="todo.dismissed" class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path
            d="M3.5 7a4.8 4.8 0 118.2 3.4M3.5 3.5V7h3.5"
            stroke="currentColor"
            stroke-width="1.4"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
        <svg v-else class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path
            d="M2.5 4h11v2.2h-11zM3.7 6.2V13h8.6V6.2M6.3 9h3.4"
            stroke="currentColor"
            stroke-width="1.4"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
      </Button>
      <Button
        variant="ghost"
        size="icon"
        class="text-[#dc2626]/75 hover:text-[#dc2626]"
        aria-label="删除"
        title="删除"
        @click="emit('remove')"
      >
        <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path
            d="M2.5 4.5h11M6.5 4.5V3h3v1.5M4 4.5l.6 8.5h6.8l.6-8.5"
            stroke="currentColor"
            stroke-width="1.4"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
      </Button>
      </div>
      <Button
        variant="ghost"
        size="icon"
        class="sm:hidden"
        :aria-label="`${todo.title} 的更多操作`"
        title="更多操作"
        @click="emit('menu', $event)"
      >
        <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <circle cx="3.5" cy="8" r="1.2" fill="currentColor" />
          <circle cx="8" cy="8" r="1.2" fill="currentColor" />
          <circle cx="12.5" cy="8" r="1.2" fill="currentColor" />
        </svg>
      </Button>
    </div>
  </article>
</template>
