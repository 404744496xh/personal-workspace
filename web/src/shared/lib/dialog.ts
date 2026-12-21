// 弹窗打开时锁定页面滚动，按打开层级计数避免嵌套弹窗互相解锁。

let openCount = 0
let previousOverflow = ''


export function lockBodyScroll(): void {
  if (typeof document === 'undefined') return
  if (openCount === 0) {
    previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
  }
  openCount += 1
}


export function unlockBodyScroll(): void {
  if (typeof document === 'undefined' || openCount === 0) return
  openCount -= 1
  if (openCount === 0) {
    document.body.style.overflow = previousOverflow
    previousOverflow = ''
  }
}
