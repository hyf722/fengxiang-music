import { computed, shallowRef } from 'vue'
import type { Track } from '../api'
import { versionsOf, normTitle } from '../utils/versions'
import type { VersionItem } from '../utils/versions'

/**
 * 版本索引：把「见过的所有曲目」按基准曲名攒起来。
 * 这样即使当前播的是歌单里那一版，只要之前搜过这首歌，也能切到别的版本。
 */
const pool = shallowRef<Track[]>([])
const MAX_POOL = 3000

function remember(tracks: Track[]) {
  if (!tracks.length) return
  const known = new Set(pool.value.map((t) => t.id))
  const fresh = tracks.filter((t) => t.id && t.title && !known.has(t.id))
  if (!fresh.length) return
  const merged = [...pool.value, ...fresh]
  pool.value = merged.length > MAX_POOL ? merged.slice(merged.length - MAX_POOL) : merged
}

/** 打开版本选择面板的目标曲目 */
const target = shallowRef<Track | null>(null)
const open = shallowRef(false)
/** 打开时的上下文列表（搜索结果/歌单），面板优先用它 */
const context = shallowRef<Track[]>([])

export function useVersions() {
  /** 当前曲目的所有版本（含自己）：有上下文就用上下文，否则用全局池 */
  const targetVersions = computed<VersionItem[]>(() => {
    if (!target.value) return []
    const local = context.value.length ? versionsOf(target.value, context.value) : []
    return local.length > 1 ? local : versionsOf(target.value, pool.value)
  })

  /** 是否有别的版本可切 */
  const hasAlternatives = (track?: Track | null) =>
    Boolean(track && versionsOf(track, pool.value).length > 1)

  function versionsFor(track?: Track | null): VersionItem[] {
    return track ? versionsOf(track, pool.value) : []
  }

  /** 某个曲名在池子里有几个版本（同一歌手） */
  function countFor(track: Track): number {
    return versionsOf(track, pool.value).length
  }

  /** 在给定列表内数版本（列表徽标用这个，数字才和眼前看到的对得上） */
  function countIn(track: Track, list: Track[]): number {
    return versionsOf(track, list).length
  }

  /** 指定列表内某首歌的所有版本 */
  function versionsIn(track: Track, list: Track[]): VersionItem[] {
    return versionsOf(track, list)
  }

  function showVersionPicker(track: Track, list?: Track[]) {
    context.value = list?.length ? list : []
    target.value = track
    open.value = true
  }

  function closePicker() {
    open.value = false
  }

  return {
    pool, target, open, targetVersions, hasAlternatives, versionsFor, countFor, countIn, versionsIn,
    remember, showVersionPicker, closePicker,
  }
}