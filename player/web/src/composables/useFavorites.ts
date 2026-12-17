import { computed, shallowRef } from 'vue'
import { api } from '../api'
import type { Track } from '../api'

/**
 * 收藏（我喜欢的音乐）。
 *
 * 原来只存 localStorage，换设备/浏览器就没了，原生 App 也读不到。
 * 现在以服务端为准，localStorage 只做离线副本：
 *
 *  - 启动时先读本地（首屏不空白），再拉服务端覆盖
 *  - 首次升级：本地有、服务端空 → 把本地的推上去，不丢数据
 *  - 增删都先改本地再打接口，点起来没延迟
 */
const KEY = 'nightdeck.favs'
const favs = shallowRef<Track[]>(loadLocal())

function loadLocal(): Track[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) || '[]')
  } catch {
    return []
  }
}

function persistLocal() {
  try {
    localStorage.setItem(KEY, JSON.stringify(favs.value))
  } catch {
    /* 隐私模式写不了，不影响使用 */
  }
}

const keyOf = (t: Track) => `${t.title}::${t.artists}`.toLowerCase()

let syncing = false
async function sync(): Promise<void> {
  if (syncing) return
  syncing = true
  try {
    const { tracks: remote } = await api.favorites()
    if (remote.length) {
      favs.value = remote
      persistLocal()
    } else if (favs.value.length) {
      // 服务端是空的但本地有：说明是升级上来的老用户，把本地推进去
      for (const t of favs.value) await api.addFavorite(t).catch(() => undefined)
    }
  } catch {
    /* 离线或未登录：继续用本地副本 */
  } finally {
    syncing = false
  }
}

export function useFavorites() {
  const isFav = (track?: Track | null) =>
    Boolean(track && favs.value.some((f) => keyOf(f) === keyOf(track)))

  function toggle(track: Track) {
    const wasFav = isFav(track)
    if (wasFav) {
      favs.value = favs.value.filter((f) => keyOf(f) !== keyOf(track))
      void api.removeFavorite(`${track.title}::${track.artists}`).catch(() => undefined)
    } else {
      favs.value = [track, ...favs.value]
      void api.addFavorite(track).catch(() => undefined)
    }
    persistLocal()
    return !wasFav
  }

  /** 单曲匹配完成后把收藏里的那条换成可播版本 */
  function replace(trackId: string, fresh: Track) {
    const idx = favs.value.findIndex((f) => f.id === trackId)
    if (idx < 0) return
    const next = favs.value.slice()
    next[idx] = { ...fresh, id: trackId }
    favs.value = next
    persistLocal()
  }

  const count = computed(() => favs.value.length)
  return { favorites: favs, count, isFav, toggle, replace, sync }
}
