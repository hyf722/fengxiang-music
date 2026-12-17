import { computed, shallowRef, watch } from 'vue'
import type { Ref } from 'vue'

/**
 * 列表多选。QQ音乐/网易云那一套：
 * Ctrl 或 Cmd 点逐个勾，Shift 点连选一段，Ctrl+A 全选，Esc 取消。
 *
 * 放在 composable 里是因为「搜索结果」和「歌单列表」是两套列表组件，
 * 各写一遍容易不一致。
 */
export function useSelection(ids: Ref<string[]>, autoClear = true) {
  const selected = shallowRef<Set<string>>(new Set())
  /** Shift 连选的锚点 */
  let anchor = -1

  const count = computed(() => selected.value.size)
  const has = (id: string) => selected.value.has(id)

  function clear() {
    if (!selected.value.size) return
    selected.value = new Set()
    anchor = -1
  }

  function selectAll() {
    selected.value = new Set(ids.value)
  }

  function toggleAt(id: string, index: number) {
    const next = new Set(selected.value)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    selected.value = next
    anchor = index
  }

  function rangeTo(id: string, index: number) {
    const list = ids.value
    const from = anchor < 0 ? index : anchor
    const [a, b] = from <= index ? [from, index] : [index, from]
    const next = new Set(selected.value)
    for (let i = a; i <= b; i++) {
      const key = list[i]
      if (key) next.add(key)
    }
    selected.value = next
    if (anchor < 0) anchor = index
  }

  /** 统一的点击分流：返回 true 表示这次点击是「选择」，调用方别再做默认行为 */
  function onClick(id: string, index: number, ev: MouseEvent): boolean {
    if (ev.ctrlKey || ev.metaKey) {
      ev.preventDefault()
      toggleAt(id, index)
      return true
    }
    if (ev.shiftKey) {
      ev.preventDefault()
      rangeTo(id, index)
      return true
    }
    return false
  }

  /** 勾选框自身的点击：Shift 仍然要能连选 */
  function onCheckbox(id: string, index: number, ev: MouseEvent) {
    ev.stopPropagation()
    if (ev.shiftKey) rangeTo(id, index)
    else toggleAt(id, index)
  }

  // 只有列表「内容」真的变了才清选择。
  // 直接 watch 数组对象不行：上游 computed 每次重算都是新数组，切个收藏都能把多选清空。
  //
  // autoClear=false 用于搜索结果这种「边搜边增长」的列表：
  // 结果一直在追加，按列表变化清空的话根本选不中。那种场景由调用方
  // 在换关键词时自己清。
  const idsKey = computed(() => ids.value.join(','))
  if (autoClear) watch(idsKey, () => clear())

  return { selected, count, has, clear, selectAll, toggleAt, rangeTo, onClick, onCheckbox }
}
