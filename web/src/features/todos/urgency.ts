import { isRecurring } from './recurrence'
import type { Todo } from './types'
import { addDays, formatDate, todayString } from '../../shared/utils'

const DUE_SOON_DAYS = 3
const STALE_DAYS = 7

export function isUrgent(todo: Todo, today = todayString()): boolean {
  if (todo.completed || todo.dismissed) return false
  // 循环任务的截止日是本期节点，每周都会进入窗口，不计入「快逾期」提醒
  if (isRecurring(todo)) return false
  if (todo.dueDate) return todo.dueDate <= addDays(today, DUE_SOON_DAYS)
  return Boolean(todo.createdAt
    && formatDate(todo.createdAt) < addDays(today, -STALE_DAYS))
}
