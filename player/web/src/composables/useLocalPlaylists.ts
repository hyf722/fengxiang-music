import { computed, shallowRef } from 'vue'
import { api } from '../api'
import type { Track } from '../api'

export interface LocalPlaylist {
  id: string
  name: string
  tracks: Track[]
  createdAt: number
}

const KEY = 'nightdeck.playlists'
/** 记录「哪些歌单服务端已经有了」，用来区分「别的设备删了」和「本地新加的」 */
const SYNCED_KEY = 'nightdeck.playlistsSynced'
/** 记住当前打开的是哪个本地歌单，刷新后能回到同一页 */
const ACTIVE_KEY = 'nightdeck.activeLocal'

/** 本地歌单：存在浏览器里，不依赖任何平台账号 */
const playlists = shallowRef<LocalPlaylist[]>(load())
/** 当前打开的歌单 id */
const activeId = shallowRef<string>(localStorage.getItem(ACTIVE_KEY) || '')

function load(): LocalPlaylist[] {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || '[]')
    return Array.isArray(raw) ? raw.filter((p) => p && p.id && p.name) : []
  } catch {
    return []
  }
}

function persist() {
  try {
    localStorage.setItem(KEY, JSON.stringify(playlists.value))
  } catch {
    /* 存储满了也不该让 UI 崩 */
  }
}

function uid() {
  return `lp_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`
}

/* ---------------- 服务端同步 ----------------
 * 歌单以前只存在浏览器里，换设备就没了。现在整份推到服务端，
 * 冲突策略是 last-write-wins（谁最后保存算谁的），不做字段级合并。
 */

function loadSynced(): Set<string> {
  try {
    const raw = JSON.parse(localStorage.getItem(SYNCED_KEY) || '[]')
    return new Set(Array.isArray(raw) ? raw : [])
  } catch {
    return new Set()
  }
}

function saveSynced(ids: Set<string>) {
  try {
    localStorage.setItem(SYNCED_KEY, JSON.stringify([...ids]))
  } catch {
    /* 写不了就算了，最坏情况是下一次多推一次 */
  }
}

function markSynced(id: string) {
  const s = loadSynced()
  s.add(id)
  saveSynced(s)
}

/** 推一个歌单上去；成功就记下「服务端有了」 */
function pushOne(p: LocalPlaylist) {
  void api
    .saveLocalPlaylist(p)
    .then(() => markSynced(p.id))
    .catch(() => undefined)
}

function pushDelete(id: string) {
  void api
    .deleteLocalPlaylist(id)
    .then(() => {
      const s = loadSynced()
      s.delete(id)
      saveSynced(s)
    })
    .catch(() => undefined)
}

/** 同一首歌按「歌名+歌手」去重，同一版本不重复加 */
const trackKey = (t: Track) => `${t.title}::${t.artists}`

export function useLocalPlaylists() {
  const count = computed(() => playlists.value.length)
  const active = computed(() => playlists.value.find((p) => p.id === activeId.value) || null)

  function create(name: string, tracks: Track[] = []): LocalPlaylist {
    const list: LocalPlaylist = { id: uid(), name: name.trim() || '新建歌单', tracks: [], createdAt: Date.now() }
    for (const t of tracks) addTrackToList(list, t)
    playlists.value = [list, ...playlists.value]
    persist()
    pushOne(list)
    return list
  }

  function rename(id: string, name: string) {
    const next = name.trim()
    if (!next) return
    playlists.value = playlists.value.map((p) => (p.id === id ? { ...p, name: next } : p))
    persist()
    const renamed = playlists.value.find((p) => p.id === id)
    if (renamed) pushOne(renamed)
  }

  function remove(id: string) {
    playlists.value = playlists.value.filter((p) => p.id !== id)
    if (activeId.value === id) activeId.value = ''
    persist()
    pushDelete(id)
  }
  function addTrackToList(list: LocalPlaylist, track: Track) {
    if (list.tracks.some((t) => trackKey(t) === trackKey(track))) return false
    list.tracks = [track, ...list.tracks]
    return true
  }

  /** 加一首歌到指定歌单；返回是否真的加进去了（已存在则 false） */
  function addTrack(id: string, track: Track): boolean {
    const target = playlists.value.find((p) => p.id === id)
    if (!target) return false
    const ok = addTrackToList(target, track)
    if (ok) {
      // shallowRef 需要换引用才会触发更新
      playlists.value = playlists.value.map((p) => (p.id === id ? { ...p, tracks: [...p.tracks] } : p))
      persist()
      const changed = playlists.value.find((p) => p.id === id)
      if (changed) pushOne(changed)
    }
    return ok
  }

  function removeTrack(id: string, track: Track) {
    playlists.value = playlists.value.map((p) =>
      p.id === id ? { ...p, tracks: p.tracks.filter((t) => trackKey(t) !== trackKey(track)) } : p,
    )
    persist()
    const changed = playlists.value.find((p) => p.id === id)
    if (changed) pushOne(changed)
  }

  /** 这首歌曲在哪些本地歌单里 */
  function playlistsContaining(track: Track): LocalPlaylist[] {
    return playlists.value.filter((p) => p.tracks.some((t) => trackKey(t) === trackKey(track)))
  }

  /** 单曲匹配完成后回填到所有含它的本地歌单 */
  function replaceTrack(trackId: string, fresh: Track) {
    playlists.value = playlists.value.map((p) => {
      const idx = p.tracks.findIndex((t) => t.id === trackId)
      if (idx < 0) return p
      const tracks = p.tracks.slice()
      tracks[idx] = { ...fresh, id: trackId }
      return { ...p, tracks }
    })
    persist()
    playlists.value.forEach((p) => {
      if (p.tracks.some((x) => x.id === trackId)) pushOne(p)
    })
  }

  /**
   * 登录后拉一次服务端歌单。
   * 服务端有就覆盖本地；服务端为空而本地有，说明是第一次用，
   * 把浏览器里攒的歌单整包推上去做迁移。
   */
  let syncing = false
  async function sync(): Promise<void> {
    if (syncing) return
    syncing = true
    try {
      const remote = ((await api.localPlaylists()).playlists || []).filter(
        (p) => p && p.id && p.name,
      )
      const local = playlists.value
      if (!remote.length && !local.length) return

      if (!remote.length) {
        // 服务端还是空的：把浏览器里攒的整包推上去（首次迁移）
        const saved = (await api.syncLocalPlaylists(local)).playlists || []
        playlists.value = saved
        persist()
        saveSynced(new Set(saved.map((p) => p.id)))
        return
      }

      const remoteIds = new Set(remote.map((p) => p.id))
      const synced = loadSynced()
      // 本地有、服务端没有：
      //   - 同步过 → 是别的设备删掉的，本地跟着删
      //   - 没同步过 → 是本机新建的，推上去
      const deletedElsewhere = local.filter((p) => !remoteIds.has(p.id) && synced.has(p.id))
      const onlyLocal = local.filter((p) => !remoteIds.has(p.id) && !synced.has(p.id))
      for (const p of deletedElsewhere) synced.delete(p.id)

      playlists.value = [...onlyLocal, ...remote].sort((a, b) => b.createdAt - a.createdAt)
      persist()
      saveSynced(new Set([...remoteIds, ...synced]))
      for (const p of onlyLocal) pushOne(p)
    } catch {
      /* 离线或未登录：保持本地数据，下次再同步 */
    } finally {
      syncing = false
    }
  }

  function open(id: string) {
    activeId.value = id
    try {
      localStorage.setItem(ACTIVE_KEY, id)
    } catch {
      /* 隐私模式写不了，不影响当前会话 */
    }
  }

  return {
    playlists, activeId, active, count,
    create, rename, remove, addTrack, removeTrack, playlistsContaining, replaceTrack, open, sync,
  }
}
