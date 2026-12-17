import { ref } from 'vue'
import { api } from '../api'

/**
 * 后端健康状态。
 * 这个应用的后端是手动起的（start-nightdeck.bat），忘了启动或者崩了很常见。
 * 没有这个探针，界面会一直转圈、什么都不说 —— 用户只能以为「坏了」。
 */
const online = ref(true)
const checked = ref(false)
let timer: number | undefined
let failures = 0

async function probe(): Promise<boolean> {
  try {
    const ctrl = new AbortController()
    const id = window.setTimeout(() => ctrl.abort(), 6000)
    const res = await fetch('/api/health', { signal: ctrl.signal })
    window.clearTimeout(id)
    const data = res.ok ? await res.json() : null
    online.value = Boolean(data && data.ok)
  } catch {
    online.value = false
  }
  checked.value = true
  // 掉线时每 3 秒重试，正常时 30 秒看一次就够
  failures = online.value ? 0 : failures + 1
  schedule(online.value ? 30000 : 3000)
  return online.value
}

function schedule(ms: number) {
  if (timer) window.clearTimeout(timer)
  timer = window.setTimeout(() => void probe(), ms)
}

export function useHealth() {
  /** 首次进入时探一次，之后由 probe 自己续期 */
  function start() {
    if (checked.value) return
    void probe()
  }

  function retry() {
    void probe()
  }

  return { online, checked, failures: () => failures, start, retry, probe }
}
