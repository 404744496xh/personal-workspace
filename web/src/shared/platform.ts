// 运行环境判断：独立服务会在页面容器上注入 data-platform="standalone"。

export function isStandalone(): boolean {
  if (typeof document === 'undefined') return false
  return document.getElementById('workspace-app')?.dataset.platform === 'standalone'
}
