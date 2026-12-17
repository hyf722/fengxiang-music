import { onUnmounted, ref } from 'vue'

/**
 * 长按（触屏版右键）。
 *
 * 桌面靠 @contextmenu 右键开菜单，但 Android WebView / 手机浏览器里长按
 * 默认是「选中文字」，根本不会触发 contextmenu——结果就是「下一首播放」
 * 「加入歌单」「下载」这些操作在手机上没有入口。
 *
 * 这里自己实现长按：按住 480ms 不移动就算，触发后返回 true 用来吞掉
 * 随后的 click，避免「长按开了菜单，松手又把歌播了」。
 */
export function useLongPress(
  fire: (x: number, y: number) => void,
  delay = 480,
) {
  let timer: ReturnType<typeof setTimeout> | null = null
  let startX = 0
  let startY = 0
  /** 刚触发过长按：接下来的 click 要忽略掉 */
  const swallowClick = ref(false)

  function clear() {
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
  }

  function onTouchStart(e: TouchEvent) {
    const t = e.touches[0]
    if (!t) return
    startX = t.clientX
    startY = t.clientY
    swallowClick.value = false
    clear()
    timer = setTimeout(() => {
      timer = null
      swallowClick.value = true
      // 轻微震动反馈，让用户知道「按住了」
      try {
        navigator.vibrate?.(12)
      } catch {
        /* 不支持就算了 */
      }
      fire(startX, startY)
    }, delay)
  }

  function onTouchMove(e: TouchEvent) {
    const t = e.touches[0]
    if (!t) return
    // 手指滑动了就是在滚动列表，取消长按
    if (Math.abs(t.clientX - startX) > 10 || Math.abs(t.clientY - startY) > 10) clear()
  }

  function onTouchEnd() {
    clear()
  }

  /** 包在 click 处理里：长按刚触发过就吃掉这次 click */
  function guardClick(fn: () => void) {
    if (swallowClick.value) {
      swallowClick.value = false
      return
    }
    fn()
  }

  onUnmounted(clear)

  // 与 useSwipe 一致：v-on="对象" 的键名不带 on 前缀
  return {
    handlers: {
      touchstart: onTouchStart,
      touchmove: onTouchMove,
      touchend: onTouchEnd,
      touchcancel: onTouchEnd,
    },
    guardClick,
  }
}

/**
 * 造一个假的 MouseEvent，喂给只认 MouseEvent 的 ContextMenu.open()。
 * 只需要 clientX / clientY / preventDefault 三个成员。
 */
export function syntheticMouse(x: number, y: number): MouseEvent {
  return {
    clientX: x,
    clientY: y,
    preventDefault() {},
    stopPropagation() {},
  } as unknown as MouseEvent
}
