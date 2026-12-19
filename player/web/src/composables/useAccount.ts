import { computed, shallowRef } from 'vue'
import { api } from '../api'
import type { Playlist, Track } from '../api'
import { useToast } from './useToast'
import { formatEta } from '../utils/format'
import { useAudioQuality } from './useAudioQuality'

/**
 * 登录 + 歌单：登录态来自后端 .sessions.json，
 * 这里只维护「当前登录了谁 / 有哪些歌单 / 歌单里的曲目与匹配进度」。
 */
type Provider = 'wechat' | 'netease' | 'qq' | 'bilibili' | 'soda'

interface MatchPayload {
  status: 'running' | 'done'
  done: number
  total: number
  matched: number
  lossless: number
  hires?: number
  quality?: string
  reused?: number
  rest?: number
  window?: number
  tracks: Track[]
}

/** 一次匹配多少首；和后台 MATCH_WINDOW 保持一致 */
const MATCH_WINDOW = 24

const sessions = shallowRef<Record<string, { user: { nickname?: string; user_id?: string | number } }>>({})
const activeProvider = shallowRef<Provider>('wechat')
const playlists = shallowRef<Playlist[]>([])
const playlistsLoading = shallowRef(false)

/** 当前打开的歌单曲目（含匹配中/已完成状态） */
const playlistTracks = shallowRef<Track[]>([])
const playlistName = shallowRef('')
const matching = shallowRef(false)
const matchProgress = shallowRef('')
/** 当前匹配任务的 token 和「还没要的那部分」数量 */
const matchToken = shallowRef('')
const matchRest = shallowRef(0)

export const PROVIDER_LABEL: Record<Provider, string> = {
  wechat: '微信 · QQ音乐',
  netease: '网易云音乐',
  qq: 'QQ音乐',
  bilibili: 'B站收藏夹',
  soda: '汽水音乐',
}

const trackKey = (t: Track) => `${t.origin_title || t.title}::${t.origin_artists || t.artists}`

export function useAccount() {
  const audioQuality = useAudioQuality()
  const loggedIn = computed(() => Object.keys(sessions.value).length > 0)
  const nickname = computed(
    () =>
      sessions.value.wechat?.user?.nickname ||
      sessions.value.qq?.user?.nickname ||
      sessions.value.netease?.user?.nickname ||
      '',
  )

  async function refresh() {
    const { sessions: s } = await api.sessions()
    sessions.value = s || {}
    const logged = Object.keys(sessions.value)
    if (logged.length && !logged.includes(activeProvider.value)) {
      activeProvider.value = (logged.find((p) => p !== 'wechat') as Provider) || 'wechat'
    }
  }

  async function loadPlaylists(provider: Provider) {
    activeProvider.value = provider
    playlistsLoading.value = true
    try {
      const res = await api.playlists(provider)
      const raw = res.playlists || []
      // 后端读不到东西时会回一条 {error}，要如实告诉用户，别当成「没有歌单」
      const failed = raw.find((p) => (p as unknown as { error?: string }).error)
      if (failed) {
        playlists.value = []
        useToast().push((failed as unknown as { error: string }).error, true)
        return
      }
      playlists.value = raw.filter((p) => p.id && p.id !== '0')
      if (!playlists.value.length) useToast().push('这个账号没有可见歌单')
    } catch (err) {
      playlists.value = []
      useToast().push(`拉取歌单失败：${(err as Error).message}`, true)
    } finally {
      playlistsLoading.value = false
    }
  }

  /**
   * 打开歌单：先秒出曲目清单，再读缓存/后台匹配可播链接。
   * 只匹配第一批（窗口），剩下的滚到底部时再追加，见 requestMoreMatches。
   */
  async function openPlaylist(provider: Provider, playlist: Playlist, force = false) {
    playlistName.value = playlist.name
    matching.value = true
    matchProgress.value = '载入曲目…'
    matchRest.value = 0
    matchToken.value = ''
    const startedAt = Date.now()
    let elapsedMs = 0
    try {
      const res = await api.playlistTracks(provider, playlist.id)
      playlistTracks.value = res.tracks || []
      matchProgress.value = `共 ${res.count} 首，读取匹配结果…`

      const job = await api.startMatch(provider, playlist.id, force, MATCH_WINDOW, audioQuality.quality.value)
      matchToken.value = job.token
      matchRest.value = job.rest
      if (job.reused) useToast().push(`复用 ${job.reused} 首已匹配结果，本次补 ${job.todo} 首`)

      const tick = async () => {
        elapsedMs = Date.now() - startedAt
        const d = (await api.matchResult(job.token)) as MatchPayload
        if (!d.tracks) {
          matching.value = false
          useToast().push('匹配任务丢失，请重新点一次歌单', true)
          return
        }
        const byKey = new Map(d.tracks.map((t) => [trackKey(t), t]))
        playlistTracks.value = playlistTracks.value.map((t) => byKey.get(trackKey(t)) ?? t)

        // 这一批还剩几首没回来。注意是「本批窗口」的剩余，不是整个歌单的剩余——
        // 按整个歌单估会得出「约剩 11 分钟」这种吓人的数字，其实屏幕上那几十行很快就好了。
        const target = job.reused + (job.window ?? 0)
        const windowLeft = Math.max(0, target - d.done)
        const finished = Math.max(1, d.done - job.reused)
        const eta =
          d.done > job.reused && windowLeft > 0
            ? ` · 本批约剩 ${formatEta((elapsedMs / finished) * windowLeft)}`
            : ''
      matchProgress.value = `已匹配 ${d.done}/${d.total} · 无损 ${d.lossless}${d.hires ? ` · Hi-Res ${d.hires}` : ''}${eta}`
        matchRest.value = (d as { rest?: number }).rest ?? 0
        if (d.status === 'done') {
          matching.value = false
          matchProgress.value = matchRest.value
            ? `${d.done}/${d.total} 首已就绪 · 滚动到底自动匹配更多`
            : `${d.total} 首 · 无损 ${d.lossless}`
          return
        }
        window.setTimeout(tick, 2000)
      }
      tick().catch((err: Error) => {
        matching.value = false
        useToast().push(`匹配失败：${err.message}`, true)
      })
    } catch (err) {
      matching.value = false
      useToast().push(`载入歌单失败：${(err as Error).message}`, true)
    }
  }

  /**
   * 滚到底部时追加一批匹配。
   * 用户在看哪一段，就优先给哪一段匹配，不用等整个歌单跑完。
   */
  async function requestMoreMatches(): Promise<boolean> {
    if (!matchToken.value || matchRest.value <= 0 || matching.value) return false
    matching.value = true
    try {
      const r = await api.matchMore(matchToken.value, MATCH_WINDOW)
      matchRest.value = r.rest
      const token = matchToken.value
      const poll = async () => {
        const d = (await api.matchResult(token)) as MatchPayload
        if (!d.tracks) {
          matching.value = false
          return
        }
        const byKey = new Map(d.tracks.map((t) => [trackKey(t), t]))
        playlistTracks.value = playlistTracks.value.map((t) => byKey.get(trackKey(t)) ?? t)
      matchProgress.value = `已匹配 ${d.done}/${d.total} · 无损 ${d.lossless}${d.hires ? ` · Hi-Res ${d.hires}` : ''}`
        matchRest.value = (d as { rest?: number }).rest ?? 0
        if (d.status === 'done') {
          matching.value = false
          matchProgress.value = matchRest.value
            ? `${d.done}/${d.total} 首已就绪 · 滚动到底自动匹配更多`
            : `${d.total} 首 · 无损 ${d.lossless}`
          return
        }
        window.setTimeout(poll, 2000)
      }
      poll().catch(() => (matching.value = false))
      return r.queued > 0
    } catch {
      matching.value = false
      return false
    }
  }

  /** 单曲匹配完成后回填：这一行立刻变成可播（可能还带上 SQ） */
  function patchTrack(trackId: string, fresh: Track) {
    const list = playlistTracks.value
    const idx = list.findIndex((t) => t.id === trackId)
    if (idx < 0) return
    const merged: Track = { ...fresh, id: trackId }
    playlistTracks.value = list.map((t, i) => (i === idx ? merged : t))
  }

  async function logout(provider: string) {
    await api.logout(provider)
    await refresh()
    if (!loggedIn.value) {
      playlists.value = []
      playlistTracks.value = []
    }
  }

  return {
    sessions,
    activeProvider,
    loggedIn,
    nickname,
    playlists,
    playlistsLoading,
    playlistTracks,
    playlistName,
    matching,
    matchProgress,
    matchRest,
    matchToken,
    refresh,
    loadPlaylists,
    openPlaylist,
    requestMoreMatches,
    patchTrack,
    logout,
  }
}
