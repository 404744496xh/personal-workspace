export type ProjectStatus =
  | 'NOT_STARTED'
  | 'DEV'
  | 'TEST'
  | 'RELEASED'
  | 'MAINTENANCE'
  | 'ARCHIVED'

interface ProjectStatusMeta {
  value: ProjectStatus
  label: string
  dot: string
  text: string
  badge: string
}

// 已上线与维护中都算进行中，只有已归档默认隐藏
export const PROJECT_STATUSES: ProjectStatusMeta[] = [
  {
    value: 'NOT_STARTED',
    label: '未开始',
    dot: 'bg-[#a1a1aa] dark:bg-[#a1a1a1]',
    text: 'text-[#52525b] dark:text-[#a1a1a1]',
    badge: 'bg-black/[0.05] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]'
  },
  {
    value: 'DEV',
    label: '开发中',
    dot: 'bg-[#64748b] dark:bg-[#94a3b8]',
    text: 'text-[#18181b] dark:text-[#ededed]',
    badge: 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]'
  },
  {
    value: 'TEST',
    label: '测试中',
    dot: 'bg-[#d97706]',
    text: 'text-[#C77700] dark:text-[#f59e0b]',
    badge: 'bg-[#d97706]/[0.12] text-[#C77700] dark:bg-[#fbbf24]/[0.16] dark:text-[#f59e0b]'
  },
  {
    value: 'RELEASED',
    label: '已上线',
    dot: 'bg-[#a855f7] dark:bg-[#a855f7]',
    text: 'text-[#8944AB] dark:text-[#a855f7]',
    badge: 'bg-[#a855f7]/[0.12] text-[#8944AB] dark:bg-[#a855f7]/[0.16] dark:text-[#a855f7]'
  },
  {
    value: 'MAINTENANCE',
    label: '维护中',
    dot: 'bg-[#30B0C7] dark:bg-[#40C8E0]',
    text: 'text-[#1F7A8C] dark:text-[#40C8E0]',
    badge: 'bg-[#30B0C7]/[0.12] text-[#1F7A8C] dark:bg-[#40C8E0]/[0.16] dark:text-[#40C8E0]'
  },
  {
    value: 'ARCHIVED',
    label: '已归档',
    dot: 'bg-[#636366] dark:bg-[#a1a1aa]',
    text: 'text-[#636366] dark:text-[#a1a1a6]',
    badge: 'bg-black/[0.06] text-[#636366] dark:bg-white/[0.08] dark:text-[#a1a1a6]'
  }
]

export const DEFAULT_PROJECT_STATUS: ProjectStatus = 'NOT_STARTED'

// 兼容旧数据里的 ACCEPTED：按已归档处理，避免历史项目突然变回开发中
function normalizeStatus(value: string | null | undefined): ProjectStatus | null {
  if (!value) return null
  if (value === 'ACCEPTED') return 'ARCHIVED'
  return PROJECT_STATUSES.some((item) => item.value === value)
    ? value as ProjectStatus
    : null
}

export function projectStatusMeta(status: ProjectStatus | string | null | undefined): ProjectStatusMeta {
  const normalized = normalizeStatus(status)
  return PROJECT_STATUSES.find((item) => item.value === normalized) ?? PROJECT_STATUSES[1]
}

export function projectStatusOf(
  project: { status?: ProjectStatus | string | null } | null | undefined
): ProjectStatus {
  return normalizeStatus(project?.status) ?? 'DEV'
}

export function todoProjectStatusOf(
  todo: { projectStatus?: ProjectStatus | string | null; project: string | null },
  projects: { name: string; status?: ProjectStatus | string | null }[]
): ProjectStatus | null {
  if (todo.projectStatus) return normalizeStatus(todo.projectStatus)
  if (!todo.project) return null
  const project = projects.find((item) => item.name === todo.project)
  return project ? projectStatusOf(project) : null
}
