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
    dot: 'bg-[#8e8e93] dark:bg-[#98989d]',
    text: 'text-[#6e6e73] dark:text-[#98989d]',
    badge: 'bg-black/[0.05] text-[#6e6e73] dark:bg-white/[0.08] dark:text-[#98989d]'
  },
  {
    value: 'DEV',
    label: '开发中',
    dot: 'bg-[#007AFF] dark:bg-[#64B5FF]',
    text: 'text-[#007AFF] dark:text-[#64B5FF]',
    badge: 'bg-[#007AFF]/[0.10] text-[#0062CC] dark:bg-[#0A84FF]/[0.16] dark:text-[#64B5FF]'
  },
  {
    value: 'TEST',
    label: '测试中',
    dot: 'bg-[#FF9500]',
    text: 'text-[#C77700] dark:text-[#FFB340]',
    badge: 'bg-[#FF9500]/[0.12] text-[#C77700] dark:bg-[#FF9F0A]/[0.16] dark:text-[#FFB340]'
  },
  {
    value: 'RELEASED',
    label: '已上线',
    dot: 'bg-[#AF52DE] dark:bg-[#BF5AF2]',
    text: 'text-[#8944AB] dark:text-[#BF5AF2]',
    badge: 'bg-[#AF52DE]/[0.12] text-[#8944AB] dark:bg-[#BF5AF2]/[0.16] dark:text-[#BF5AF2]'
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
    dot: 'bg-[#636366] dark:bg-[#8e8e93]',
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
