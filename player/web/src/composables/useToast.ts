import { shallowRef } from 'vue'

export interface Toast {
  id: number
  text: string
  error?: boolean
}

/**
 * 极简全局 toast：任何组件 push 一条，ToastHost 负责渲染与自动消失。
 *
 * 同一句话短时间内重复推送会被合并（只留一条并重置计时）——
 * 自动跳歌时连着几首都失败，不做合并会糊半屏，反而看不清。
 */
const items = shallowRef<Toast[]>([])
let seq = 0
/** 当前还在显示的消息：text → 计时器，用来做去重 */
const live = new Map<string, { timer: number; at: number }>()
const DEDUPE_MS = 6000
/** 同时最多显示几条，超出丢掉最老的 */
const MAX_ITEMS = 3

function drop(id: number) {
  items.value = items.value.filter((t) => t.id !== id)
}

function push(text: string, error = false, ttl = 3200) {
  const now = Date.now()
  const existing = live.get(text)
  if (existing && now - existing.at < DEDUPE_MS) {
    // 同样的提示还在：只重置它的显示时间，不再叠加一条
    window.clearTimeout(existing.timer)
    existing.at = now
    const stillThere = items.value.find((t) => t.text === text)
    if (stillThere) drop(stillThere.id)
    const id = ++seq
    items.value = [...items.value, { id, text, error }].slice(-MAX_ITEMS)
    existing.timer = window.setTimeout(() => {
      drop(id)
      live.delete(text)
    }, ttl)
    return
  }

  const id = ++seq
  items.value = [...items.value, { id, text, error }].slice(-MAX_ITEMS)
  const timer = window.setTimeout(() => {
    drop(id)
    live.delete(text)
  }, ttl)
  live.set(text, { timer, at: now })
}

export function useToast() {
  return { items, push }
}
