import { onUnmounted, ref } from 'vue'

export type SwipeDir = 'left' | 'right' | 'up' | 'down'

/**
 * 触屏滑动手势。
 *
 * 手机上没有鼠标滚轮和右键，QQ 音乐那类播放器靠手势补：
 * 左右滑切换标签页，下滑关掉正在看的浮层。
 *
 * 判定要点：
 *  - 位移要够长（默认 64px），否则会被当成误触
 *  - 主方向要明显压过另一个方向（默认 1.6 倍），避免斜着滑时和滚动抢手势
 *  - 用 touch 而非 pointer 事件，Android WebView 上更稳
 */
export function useSwipe(
  fire: (dir: SwipeDir) => void,
  opts: { minDistance?: number; dominance?: number; maxDuration?: number } = {},
) {
  const minDistance = opts.minDistance ?? 64
  const dominance = opts.dominance ?? 1.6
  const maxDuration = opts.maxDuration ?? 800

  let startX = 0
  let startY = 0
  let startT = 0
  let active = false
  /** 正在滑动：让外层可以在滑动期间临时禁用滚动 */
  const swiping = ref(false)

  function reset() {
    active = false
    swiping.value = false
  }

  function onTouchStart(e: TouchEvent) {
    // 多指（缩放）不参与
    if (e.touches.length !== 1) {
      reset()
      return
    }
    const t = e.touches[0]
    startX = t.clientX
    startY = t.clientY
    startT = Date.now()
    active = true
    swiping.value = false
  }

  function onTouchEnd(e: TouchEvent) {
    if (!active) return
    const t = e.changedTouches[0]
    if (!t) {
      reset()
      return
    }
    const dx = t.clientX - startX
    const dy = t.clientY - startY
    const dt = Date.now() - startT
    reset()

    if (dt > maxDuration) return

    const ax = Math.abs(dx)
    const ay = Math.abs(dy)

    if (ax >= minDistance && ax >= ay * dominance) {
      fire(dx < 0 ? 'left' : 'right')
    } else if (ay >= minDistance && ay >= ax * dominance) {
      fire(dy < 0 ? 'up' : 'down')
    }
  }

  onUnmounted(reset)

  // 注意：v-on="对象" 的键名不带 on 前缀（等价 @touchstart 等）
  return {
    handlers: {
      touchstart: onTouchStart,
      touchend: onTouchEnd,
      touchcancel: reset,
    },
  }
}
