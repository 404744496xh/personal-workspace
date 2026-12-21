import { ref, watch } from 'vue'

const STORAGE_KEY = 'workspace:tools-collapsed'

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === '1'
  } catch {
    return false
  }
}

// 折叠全部（快捷键）同时收起侧栏与当前页面的工具区，文档编辑器内部不受影响
export const toolsCollapsed = ref(readCollapsed())

watch(toolsCollapsed, (value) => {
  try {
    localStorage.setItem(STORAGE_KEY, value ? '1' : '0')
  } catch {
    // 隐私模式可能拒绝写入；内存中的折叠状态仍生效
  }
})
