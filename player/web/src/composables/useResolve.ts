import { shallowRef } from 'vue'
import { api } from '../api'
import type { Track } from '../api'
import { usePlayer, setTrackResolver, setLinkRetry } from './usePlayer'
import { useToast } from './useToast'
import { useAudioQuality } from './useAudioQuality'

/**
 * 「点了就放」：未匹配的歌先插队匹配，好了立刻播。
 *
 * 以前点未匹配的歌是没有任何反应的（url 为空），只能干等整批后台匹配跑完。
 * 现在点击即插到匹配队首，通常 1-3 秒就能播。
 */

/** 正在匹配的曲目 id，列表行据此显示转圈 */
const resolvingId = shallowRef<string>('')
const errors = new Map<string, string>()
const prefetching = new Set<string>()

const POLL_MS = 600
const TIMEOUT_MS = 25000

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

/** 播放器切歌时如果撞上未匹配的曲目，交给这里补一下 */
let resolverRegistered = false

export function useResolve() {
  const player = usePlayer()
  const { push } = useToast()
  const audioQuality = useAudioQuality()

  if (!resolverRegistered) {
    resolverRegistered = true
    setTrackResolver(async (track: Track) => {
      try {
        const quality = audioQuality.quality.value
        const first = await api.matchOne(track, false, quality)
        if (first.state === 'ready' && first.track) return first.track
        return (await waitFor(track, quality)) ?? null
      } catch {
        return null
      }
    })
    // 直链过期：丢掉旧缓存重新匹配一条
    setLinkRetry(async (track: Track) => {
      try {
        const quality = audioQuality.quality.value
        const first = await api.matchOne(track, true, quality)
        if (first.state === 'ready' && first.track) return first.track
        return (await waitFor(track, quality)) ?? null
      } catch {
        return null
      }
    })
  }

  /** 有 url 且不是待匹配态，就能直接播 */
  function playable(track: Track): boolean {
    return Boolean(track.url) && !track.unresolved
  }

  async function waitFor(track: Track, quality = audioQuality.quality.value): Promise<Track | null> {
    const started = Date.now()
    while (Date.now() - started < TIMEOUT_MS) {
      await sleep(POLL_MS)
      const res = await api.matchOneStatus(
        track.origin_title || track.title,
        track.origin_artists || track.artists,
        quality,
      )
      if (res.state === 'ready' && res.track) return res.track
      if (res.state === 'unknown') return null
    }
    return null
  }

  /**
   * 播放一首歌；未匹配就先插队匹配。
   * onResolved 用来把匹配结果回填到列表里（让这一行变成可播/SQ）。
   */
  async function play(track: Track, queue?: Track[], onResolved?: (fresh: Track) => void) {
    if (playable(track)) {
      player.playTrack(track, queue)
      return
    }

    resolvingId.value = track.id
    try {
      const quality = audioQuality.quality.value
      const first = await api.matchOne(track, false, quality)
      let fresh = first.state === 'ready' ? first.track : null
      if (!fresh) fresh = await waitFor(track, quality) ?? undefined

      if (fresh && fresh.url) {
        onResolved?.(fresh)
        player.playTrack(fresh, (queue || []).map((t) => (t.id === track.id ? fresh! : t)))
        return
      }
      // 没匹配到：给出明确原因，而不是静默失败
      const reason = (fresh as { error?: string } | undefined)?.error || '没有找到可播放的音源'
      errors.set(track.id, reason)
      push(`「${track.title}」匹配失败：${reason}`, true)
    } catch (err) {
      push(`「${track.title}」匹配出错：${(err as Error).message}`, true)
    } finally {
      resolvingId.value = ''
    }
  }

  /** 这首歌是不是正在为它匹配 */
  function isResolving(track?: Track | null): boolean {
    return Boolean(track && resolvingId.value === track.id)
  }

  function errorFor(track?: Track | null): string {
    return track ? errors.get(track.id) || '' : ''
  }

  /**
   * 公开歌单没有服务端批量匹配任务：打开时先把首屏几首按顺序预热。
   * 只占一个 fast 槽，用户点别的歌仍有另一个槽可用，点击不会被预热拖住。
   */
  async function prefetch(
    tracks: Track[],
    onResolved?: (fresh: Track, original: Track) => void,
    limit = 4,
  ) {
    const queue = tracks
      .filter((t) => !playable(t) && !prefetching.has(t.id))
      .slice(0, limit)
    for (const track of queue) {
      prefetching.add(track.id)
      try {
        const quality = audioQuality.quality.value
        const first = await api.matchOne(track, false, quality)
        let fresh: Track | null = first.state === 'ready' ? first.track ?? null : null
        if (!fresh) fresh = await waitFor(track, quality)
        if (fresh?.url) onResolved?.(fresh, track)
      } catch {
        /* 预热失败静默；用户点的时候会再走一遍并给出错误 */
      } finally {
        prefetching.delete(track.id)
      }
    }
  }

  return { resolvingId, play, playable, isResolving, errorFor, prefetch }
}
