import { createApp } from 'vue'
import App from './App.vue'
import WikiStandalone from './features/wiki/WikiStandalone.vue'
import { watchColorScheme } from './shared/theme'
import './styles.css'

// Excalidraw 的字体默认走 CDN，指向本地复制出来的资源目录
window.EXCALIDRAW_ASSET_PATH = `${import.meta.env.BASE_URL}excalidraw/`

const params = new URLSearchParams(window.location.search)
if (params.get('wiki') && params.get('standalone') === '1') {
  createApp(WikiStandalone).mount('#workspace-app')
} else {
  createApp(App).mount('#workspace-app')
}
watchColorScheme()
