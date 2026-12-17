import { computed, shallowRef, watch } from 'vue'
import { useToast } from './useToast'
import { streamUrl, coverUrl } from '../api'
import type { Track } from '../api'

export type PlayMode = 'order' | 'single' | 'shuffle'

const MODE_ORDER: PlayMode[] = ['order', 'single', 'shuffle']
export const MODE_LABEL: Record<PlayMode, string> = {
  // 列表放完会回到开头，所以叫「列表循环」而不是「顺序播放」——
  // 主流播放器（QQ/网易云）也是这个叫法，用户预期才对得上。
  order: '列表循环',
  single: '单曲循环',
  shuffle: '随机播放',
}

/** 最近播放：存本地，刷新后还能看到 */
const HISTORY_KEY = 'nightdeck.history'
const MAX_HISTORY = 60
/** 队列也存一份：刷新页面不该把排好的队列清空 */
const QUEUE_KEY = 'nightdeck.queue'
const MAX_QUEUE = 400

/**
 * 全局唯一的播放器状态：一个 <audio> 元素 + 队列 + 进度。
 * 所有组件共享同一个实例，避免多处各自持有一份"当前歌曲"。
 */
const audio = new Audio()
audio.preload = 'auto'

const current = shallowRef<Track | null>(null)
const queue = shallowRef<Track[]>(loadQueue())
const playing = shallowRef(false)
const time = shallowRef(0)
const duration = shallowRef(0)
const volume = shallowRef(Number(localStorage.getItem('nightdeck.volume') ?? 0.85))
const muted = shallowRef(false)
const loading = shallowRef(false)
const mode = shallowRef<PlayMode>((localStorage.getItem('nightdeck.mode') as PlayMode) || 'order')
const history = shallowRef<Track[]>(loadHistory())

audio.volume = volume.value

function loadHistory(): Track[] {
  try {
    return JSON.parse(localStorage.getItem(HISTORY_KEY) || '[]')
  } catch {
    return []
  }
}

function pushHistory(track: Track) {
  const rest = history.value.filter((t) => t.id !== track.id && !(t.title === track.title && t.artists === track.artists))
  history.value = [track, ...rest].slice(0, MAX_HISTORY)
  localStorage.setItem(HISTORY_KEY, JSON.stringify(history.value))
}

function loadQueue(): Track[] {
  try {
    const raw = JSON.parse(localStorage.getItem(QUEUE_KEY) || '[]')
    return Array.isArray(raw) ? raw.filter((t) => t && t.id && t.title) : []
  } catch {
    return []
  }
}

/** 队列变更就落盘（Track 都是纯数据，可直接序列化） */
function saveQueue(list: Track[]) {
  try {
    localStorage.setItem(QUEUE_KEY, JSON.stringify(list.slice(0, MAX_QUEUE)))
  } catch {
    /* 配额满了就算了，队列丢了不影响播放 */
  }
}

// 所有改队列的地方都是整体替换（queue.value = [...]），监听引用就够
watch(queue, (v) => saveQueue(v))

audio.addEventListener('play', () => {
  playing.value = true
  if ('mediaSession' in navigator) navigator.mediaSession.playbackState = 'playing'
  notifyHost(true)
})
audio.addEventListener('pause', () => {
  playing.value = false
  if ('mediaSession' in navigator) navigator.mediaSession.playbackState = 'paused'
  notifyHost(false)
})
audio.addEventListener('timeupdate', () => {
  time.value = audio.currentTime
  // 每 5 秒同步一次系统进度就够了，太频繁会拖慢主线程
  if (Math.abs(audio.currentTime - lastPositionSync) >= 5) {
    lastPositionSync = audio.currentTime
    syncPositionState()
  }
})
audio.addEventListener('loadedmetadata', () => {
  duration.value = audio.duration || 0
  lastPositionSync = 0
  syncPositionState()
})
audio.addEventListener('waiting', () => (loading.value = true))
audio.addEventListener('playing', () => {
  loading.value = false
  // 能放出声就说明这条链是好的，把连续失败计数清零
  noteSuccess()
})
audio.addEventListener('ended', () => {
  // 单曲循环由 audio.loop 负责；这里只处理"放完自动下一首"
  if (mode.value !== 'single') playNext()
})

let lastPositionSync = 0

/**
 * 把播放状态告诉安卓壳。
 *
 * App 里跑着个 WebView，切到后台后系统很快会冻结进程，音频就断了。
 * 原生侧收到「开始播放」会拉起一个 mediaPlayback 前台服务保住进程，
 * 并在通知栏显示歌名；暂停时撤掉。浏览器里 window.ShiyinHost 不存在，静默跳过。
 */
function notifyHost(isPlaying: boolean) {
  const host = (window as unknown as {
    ShiyinHost?: { onPlayback?: (t: string, a: string) => void; onPaused?: () => void }
  }).ShiyinHost
  if (!host) return
  try {
    if (isPlaying) {
      const t = current.value
      host.onPlayback?.(t?.title || '', t?.artists || '')
    } else {
      host.onPaused?.()
    }
  } catch {
    /* 壳版本旧、方法不存在等情况一律忽略，不影响播放 */
  }
}

/** 已经重试过换链的曲目 id，防止死循环 */
const linkRetried = new Set<string>()

/**
 * play() 被 reject 不等于「放不出来」。
 *
 * <audio>.play() 返回的 Promise 在这些情况下也会拒绝：
 *   · AbortError      —— 播放被新的 load/pause 打断（切歌、连点、换源）
 *   · NotAllowedError —— 浏览器自动播放策略
 * 真正拉不到流时，'error' 事件会先触发、audio.error 会被设上。
 * 所以只有「audio.error 有值」才当成音源问题，否则就是虚惊一场。
 */
function isRealMediaFailure(): boolean {
  return Boolean(audio.error)
}

function onPlayRejected(track: Track, err: unknown) {
  const name = (err as { name?: string } | null)?.name
  // 被打断 / 被策略拦：歌本身没问题，别弹「链接失效」
  if (name === 'AbortError' || name === 'NotAllowedError') {
    loading.value = false
    return
  }
  if (!isRealMediaFailure()) {
    loading.value = false
    return
  }
  void handlePlayFailure(track)
}

/**
 * 连续失败计数。
 * 队列里如果一大片都是失效链接，自动跳歌会一首首撞过去，
 * 几十条提示刷屏还停不下来。连挂 3 首就停手，让用户自己决定。
 */
let consecutiveFailures = 0
const MAX_CONSECUTIVE_FAILURES = 3

function noteFailure() {
  consecutiveFailures++
  if (consecutiveFailures < MAX_CONSECUTIVE_FAILURES) return false
  consecutiveFailures = 0
  audio.pause()
  loading.value = false
  playing.value = false
  useToast().push('连续几首都失效了，先停下——换个版本或重新匹配这个歌单试试', true, 6000)
  return true
}

function noteSuccess() {
  consecutiveFailures = 0
}

/**
 * 拉流失败的处理：先试一次「丢掉旧缓存重新匹配」。
 * 很多源（酷我、部分 CDN）给的直链带时效，几小时后必然 410，
 * 这时候重新匹配就能拿到新链，用户不用手动换版本。
 */
async function handlePlayFailure(track: Track) {
  if (!retryLink || linkRetried.has(track.id)) {
    loading.value = false
    if (!noteFailure()) useToast().push('音源拉流失败，换个版本试试', true)
    return
  }
  linkRetried.add(track.id)
  loading.value = true
  useToast().push('音源链接已失效，正在重新获取…')
  const fresh = await retryLink(track).catch(() => null)
  if (!fresh?.url) {
    loading.value = false
    if (!noteFailure()) useToast().push('没能找到可播版本，试试其他版本', true)
    return
  }
  // 当前曲目可能已经被用户切走了，别再抢回来
  if (current.value?.id !== track.id) {
    loading.value = false
    return
  }
  current.value = fresh
  queue.value = queue.value.map((x) => (x.id === track.id ? fresh : x))
  // 历史记录里存的是旧链接，不更新的话下次从「最近播放」点还是失效的
  pushHistory(fresh)
  audio.src = streamUrl(fresh)
  audio.play().catch((err) => {
    loading.value = false
    if (!isRealMediaFailure()) return
    if (!noteFailure()) useToast().push('换源后仍无法播放', true)
  })
}

function playTrack(track: Track, list?: Track[]) {
  if (track.unresolved || !track.url) {
    useToast().push('这首还没匹配到可播版本')
    return
  }
  if (list?.length) queue.value = list
  else if (!queue.value.some((t) => t.id === track.id)) queue.value = [...queue.value, track]

  current.value = track
  time.value = 0
  duration.value = track.duration || 0
  loading.value = true
  pushHistory(track)
  syncMediaSession(track)
  audio.src = streamUrl(track)
  audio.play().catch((err) => onPlayRejected(track, err))
}

/**
 * 系统媒体控制：键盘上的播放/暂停/上一首/下一首、Windows 音量浮层、
 * 锁屏和蓝牙耳机上的控制键，都走这套 MediaSession。
 * 商用播放器基本都有，缺了会让用户觉得「这不是个正经播放器」。
 */
function syncMediaSession(track: Track) {
  if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return
  const ms = navigator.mediaSession
  const artwork: MediaImage[] = []
  if (track.cover) {
    const src = `${window.location.origin}${coverUrl(track.cover)}`
    artwork.push({ src, sizes: '300x300', type: 'image/jpeg' })
  }
  try {
    ms.metadata = new MediaMetadata({
      title: track.title,
      artist: track.artists || '未知歌手',
      album: track.album || '',
      artwork,
    })
  } catch {
    /* 部分浏览器不认 artwork 尺寸声明，跳过就好 */
  }
}

function bindMediaSession() {
  if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return
  const ms = navigator.mediaSession
  const safe = (action: MediaSessionAction, fn: MediaSessionActionHandler) => {
    try {
      ms.setActionHandler(action, fn)
    } catch {
      /* 浏览器不支持这个 action，忽略 */
    }
  }
  safe('play', () => void audio.play().catch(() => undefined))
  safe('pause', () => audio.pause())
  safe('previoustrack', () => playPrev())
  safe('nexttrack', () => playNext())
  safe('seekbackward', (d) => {
    audio.currentTime = Math.max(0, audio.currentTime - (d.seekOffset || 10))
  })
  safe('seekforward', (d) => {
    audio.currentTime = Math.min(audio.duration || 0, audio.currentTime + (d.seekOffset || 10))
  })
  safe('seekto', (d) => {
    if (typeof d.seekTime === 'number') audio.currentTime = d.seekTime
  })
  safe('stop', () => {
    audio.pause()
    audio.currentTime = 0
  })
}

bindMediaSession()

/** 进度同步到系统控制中心（锁屏上的进度条） */
function syncPositionState() {
  if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return
  if (!audio.duration || !Number.isFinite(audio.duration)) return
  try {
    navigator.mediaSession.setPositionState({
      duration: audio.duration,
      position: Math.min(audio.currentTime, audio.duration),
      playbackRate: audio.playbackRate,
    })
  } catch {
    /* 时长还没就绪时会抛，忽略 */
  }
}

function toggle() {
  if (!current.value) return
  if (audio.paused) audio.play().catch(() => undefined)
  else audio.pause()
}

const playableQueue = computed(() => queue.value.filter((t) => t.url && !t.unresolved))

const isPlayable = (t?: Track | null): boolean => Boolean(t && t.url && !t.unresolved)

/**
 * 未匹配的曲目需要「先匹配再播」。这个钩子由 useResolve 注册，
 * 放这里是为了避免 usePlayer ←→ useResolve 的循环依赖。
 */
let trackResolver: ((t: Track) => Promise<Track | null>) | null = null
export function setTrackResolver(fn: (t: Track) => Promise<Track | null>) {
  trackResolver = fn
}

/**
 * 直链过期自愈。
 * 酷我/部分 CDN 的播放地址带时效，放几个小时就 410 Gone。
 * 撞上这种情况自动重新匹配一次换条新链，用户只看到「重新获取音源…」。
 * 每首只重试一次，避免跟失效源死循环。
 */
let retryLink: ((t: Track) => Promise<Track | null>) | null = null
export function setLinkRetry(fn: (t: Track) => Promise<Track | null>) {
  retryLink = fn
}

/** 沿着队列按方向找下一首；优先返回能直接播的 */
function step(offset: number) {
  const list = queue.value
  if (!list.length) return

  if (mode.value === 'shuffle' && list.length > 1) {
    const pool = list.filter((t) => isPlayable(t) && t.id !== current.value?.id)
    if (pool.length) {
      playTrack(pool[Math.floor(Math.random() * pool.length)])
      return
    }
  }

  const n = list.length
  const curIdx = current.value ? list.findIndex((t) => t.id === current.value!.id) : -1
  const start = curIdx >= 0 ? curIdx : offset > 0 ? -1 : n
  const pick = (i: number) => list[(((start + offset * i) % n) + n) % n]

  // 第一轮：跳过还没匹配的，先播放能播的
  for (let i = 1; i <= n; i++) {
    const cand = pick(i)
    if (!cand || cand.id === current.value?.id) continue
    if (isPlayable(cand)) {
      playTrack(cand)
      return
    }
  }

  // 整队都没匹配好：挑下一首去匹配，好了立刻播
  for (let i = 1; i <= n; i++) {
    const cand = pick(i)
    if (!cand || cand.id === current.value?.id) continue
    if (trackResolver) {
      useToast().push(`「${cand.title}」还没匹配，正在补…`)
      trackResolver(cand)
        .then((fresh) => {
          if (fresh && fresh.url) playTrack(fresh)
          else useToast().push(`「${cand.title}」没找到可播版本`, true)
        })
        .catch(() => useToast().push(`「${cand.title}」匹配失败`, true))
    } else {
      useToast().push('这首还没匹配到可播版本', true)
    }
    return
  }
}

function playNext() {
  step(1)
}

/** 播过这么久再按「上一首」，按主流播放器的约定是重播当前这首 */
const PREV_RESTART_S = 3

function playPrev() {
  // Spotify / QQ音乐 / 网易云都是这个逻辑：
  // 歌已经放了一会儿，按上一首只是回到开头；刚切过来才真的退到上一首。
  // 不然手滑一下就把听到一半的歌切走了。
  if (current.value && audio.currentTime > PREV_RESTART_S) {
    audio.currentTime = 0
    time.value = 0
    syncPositionState()
    if (audio.paused) audio.play().catch(() => undefined)
    return
  }
  step(-1)
}

/** 三态循环切换，和 QQ 音乐一样点一下换一种 */
function cycleMode() {
  const next = MODE_ORDER[(MODE_ORDER.indexOf(mode.value) + 1) % MODE_ORDER.length]
  setMode(next)
  useToast().push(`已切换到${MODE_LABEL[next]}`)
}

function setMode(next: PlayMode) {
  mode.value = next
  localStorage.setItem('nightdeck.mode', next)
  audio.loop = next === 'single'
}

function seek(ratio: number) {
  if (!duration.value) return
  audio.currentTime = Math.min(1, Math.max(0, ratio)) * duration.value
  time.value = audio.currentTime
}

function setVolume(v: number) {
  volume.value = Math.min(1, Math.max(0, v))
  audio.volume = volume.value
  muted.value = volume.value === 0
  if (volume.value > 0) localStorage.setItem('nightdeck.volume', String(volume.value))
}

function toggleMute() {
  muted.value = !muted.value
  audio.muted = muted.value
  useToast().push(muted.value ? '已静音' : '取消静音')
}

/** 从队列移除一首；如果移除的是当前曲目，自动播下一首 */
function removeFromQueue(track: Track) {
  const wasCurrent = current.value?.id === track.id
  queue.value = queue.value.filter((t) => t.id !== track.id)
  if (wasCurrent) playNext()
}

/** 把队列里的某一首拖到另一首的位置（拖拽排序用） */
function moveInQueue(trackId: string, beforeId: string) {
  if (trackId === beforeId) return
  const list = queue.value.slice()
  const from = list.findIndex((t) => t.id === trackId)
  const to = list.findIndex((t) => t.id === beforeId)
  if (from < 0 || to < 0) return
  const [moved] = list.splice(from, 1)
  list.splice(to, 0, moved)
  queue.value = list
}

function clearQueue() {
  queue.value = []
  audio.pause()
  audio.src = ''
  current.value = null
  playing.value = false
  time.value = 0
  duration.value = 0
}

function clearHistory() {
  history.value = []
  localStorage.removeItem(HISTORY_KEY)
}

/** 「下一首播放」：插到当前曲目后面 */
function playNextUp(track: Track) {
  const rest = queue.value.filter((t) => t.id !== track.id)
  const curIdx = rest.findIndex((t) => t.id === current.value?.id)
  // 没有正在播放的（或当前曲不在队列里）就放到队首，而不是默默追加到末尾
  const at = curIdx >= 0 ? curIdx + 1 : 0
  rest.splice(at, 0, track)
  queue.value = rest
  useToast().push(
    curIdx >= 0 || current.value
      ? `下一首播放：${track.title}`
      : `已加入队列开头：${track.title}（还没在播放，点任意一首开始）`,
  )
}

const progress = computed(() => (duration.value ? time.value / duration.value : 0))

// 初始化时把单曲循环状态同步给 audio
audio.loop = mode.value === 'single'

export function usePlayer() {
  return {
    current,
    queue,
    playing,
    time,
    duration,
    volume,
    muted,
    loading,
    progress,
    playableQueue,
    mode,
    history,
    playTrack,
    toggle,
    playNext,
    playPrev,
    seek,
    setVolume,
    toggleMute,
    cycleMode,
    setMode,
    removeFromQueue,
    moveInQueue,
    clearQueue,
    clearHistory,
    playNextUp,
  }
}
