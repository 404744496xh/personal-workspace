import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  base: '/plugins/personal-workspace/assets/',
  plugins: [vue(), tailwindcss()],
  // Excalidraw 读取这个变量选择 preact/react 适配层，构建时替换掉避免 process 未定义
  define: {
    'process.env.IS_PREACT': JSON.stringify('false')
  },
  build: {
    outDir: 'build/dist',
    emptyOutDir: true,
    cssCodeSplit: false,
    sourcemap: false,
    rollupOptions: {
      output: {
        entryFileNames: 'workspace.js',
        chunkFileNames: 'workspace-[name].js',
        // 字体等资源不能都叫 workspace.[ext]，会互相覆盖；CSS 保持固定名字，
        // server 的页面模板里硬编码引用了 workspace.css
        assetFileNames: (asset) =>
          asset.name?.endsWith('.css') ? 'workspace.css' : 'assets/[name]-[hash][extname]'
      }
    }
  }
})
