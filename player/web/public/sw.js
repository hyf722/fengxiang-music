/* 蜂享音乐 · Service Worker
 *
 * 只做两件事：让应用可安装（PWA），以及断网时还能打开壳子。
 * 音频和 /api 一律走网络——缓存住歌单或直链只会让用户听到过期的歌。
 */

const VERSION = 'shiyin-v1'
const SHELL = ['/', '/logo.svg', '/manifest.webmanifest', '/logo-192.png']

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(VERSION).then((cache) => cache.addAll(SHELL).catch(() => {})),
  )
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (event) => {
  const { request } = event
  if (request.method !== 'GET') return

  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return

  // 接口和音频流不缓存
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/stream/')) return

  // 页面导航：先走网络（保证拿到最新壳子），断网时退回缓存
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((res) => {
          const copy = res.clone()
          caches.open(VERSION).then((c) => c.put('/', copy)).catch(() => {})
          return res
        })
        .catch(() => caches.match('/').then((hit) => hit || Response.error())),
    )
    return
  }

  // 静态资源：缓存优先，后台顺手更新
  event.respondWith(
    caches.match(request).then((hit) => {
      const network = fetch(request)
        .then((res) => {
          if (res && res.status === 200) {
            const copy = res.clone()
            caches.open(VERSION).then((c) => c.put(request, copy)).catch(() => {})
          }
          return res
        })
        .catch(() => hit || Response.error())
      return hit || network
    }),
  )
})
