import { createApp } from 'vue'
import App from './App.vue'
import './assets/tokens.css'

createApp(App).mount('#app')

// 注册 Service Worker：让浏览器把蜂享音乐当应用安装，断网时也能打开壳子。
// 开发环境不注册，免得构建产物更新时被旧缓存挡住。
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {
      // 注册失败不影响使用，只是少了「安装到桌面」
    })
  })
}
