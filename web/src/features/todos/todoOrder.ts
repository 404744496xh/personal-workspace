import type { Priority } from '../../shared/types'
import type { Todo } from './types'
import { isRecurring } from './recurrence'
import { addDays, todayString } from '../../shared/utils'

const PRIORITY_RANK: Record<Priority, number> = { HIGH: 3, MEDIUM: 2, LOW: 1 }
const DUE_SOON_DAYS = 3

export function isOpenTodo(todo: Todo): boolean {
  return !todo.completed && !todo.dismissed
}

// 0 逾期 / 1 今天 / 2 三天内 / 3 未来 / 4 无截止
export function attentionBucket(todo: Todo, today = todayString()): number {
  if (!todo.dueDate) return 4
  if (todo.dueDate < today) return 0
  if (todo.dueDate === today) return 1
  if (todo.dueDate <= addDays(today, DUE_SOON_DAYS)) return 2
  return 3
}

function finishedAt(todo: Todo): string {
  return todo.completedAt ?? todo.dismissedAt ?? todo.createdAt ?? ''
}

/**
 * 到期优先：未完成在前；未完成里置顶 → 普通待办 → 循环待办（周报这类例行任务沉底）
 * → 逾期 → 今天 → 三天内 → 未来 → 无截止；完成的按完成时间倒序。
 */
export function compareAttention(a: Todo, b: Todo, today = todayString()): number {
  const openA = isOpenTodo(a)
  const openB = isOpenTodo(b)
  if (openA !== openB) return openA ? -1 : 1
  if (!openA) return finishedAt(b).localeCompare(finishedAt(a))
  if (a.pinned !== b.pinned) return a.pinned ? -1 : 1
  // 循环任务（写周报、年终总结等）默认排在普通待办之后，避免例行事项占据首屏
  const recurringA = isRecurring(a)
  const recurringB = isRecurring(b)
  if (recurringA !== recurringB) return recurringA ? 1 : -1
  const bucketA = attentionBucket(a, today)
  const bucketB = attentionBucket(b, today)
  if (bucketA !== bucketB) return bucketA - bucketB
  if (a.dueDate !== b.dueDate) return (a.dueDate ?? '').localeCompare(b.dueDate ?? '')
  const byPriority = PRIORITY_RANK[b.priority] - PRIORITY_RANK[a.priority]
  if (byPriority) return byPriority
  return (b.createdAt ?? '').localeCompare(a.createdAt ?? '')
}
