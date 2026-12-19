import { computed, shallowRef } from 'vue'
import { api } from '../api'
import type { SearchPayload, Track } from '../api'
import { useToast } from './useToast'
import { useAudioQuality, qualityLabel } from './useAudioQuality'
import type { AudioQualityMode } from './useAudioQuality'

/**
 * 搜索是「先返回 token，再轮询」的模型：后端把先到的源先推上来，
 * 这里负责把增量结果合并进列表并追踪进度。
 */
const keyword = shallowRef('')
const tracks = shallowRef<Track[]>([])
const phase = shallowRef<'idle' | 'searching' | 'done'>('idle')
const progressText = shallowRef('')
const losslessCount = shallowRef(0)
const hiResCount = shallowRef(0)
const verifiedLosslessCount = shallowRef(0)
const audioQuality = useAudioQuality()
let activeQuality: AudioQualityMode = audioQuality.quality.value
/** 默认展示全部结果；要只看无损用列表上方的 SQ 筛选 */
const onlyLossless = shallowRef(false)
/** 「更多音源」偏好：记住上次的选择，下次搜索自动沿用 */
const MORE_KEY = 'nightdeck.moreSources'
const moreSources = shallowRef(localStorage.getItem(MORE_KEY) === '1')
/** 本次搜索用到的音源数量 */
const sourceCount = shallowRef(0)
/** 一条都没搜到、且多数音源超时或报错——这种情况重试一次通常就好 */
const degraded = shallowRef(false)
/** 结果排序：默认按音源优先级，也可以把无损/短歌顶上来 */
export type SortBy = 'default' | 'lossless' | 'duration'
const sortBy = shallowRef<SortBy>('default')
let pollTimer: number | undefined
let activeToken = ''

const visible = computed(() => {
  // 「只看无损」由列表自身的筛选按钮管，这里只负责排序
  const list = tracks.value.slice()
  if (sortBy.value === 'lossless') {
    // 真 Hi-Res 优先，其次已校验无损，再其次未校验无损；同档保持后端顺序
    list.sort((a, b) => (b.quality_rank ?? Number(Boolean(b.lossless))) - (a.quality_rank ?? Number(Boolean(a.lossless))))
  } else if (sortBy.value === 'duration') {
    list.sort((a, b) => (a.duration || 1e9) - (b.duration || 1e9))
  }
  return list
})

function stopPoll() {
  if (pollTimer) window.clearInterval(pollTimer)
  pollTimer = undefined
}

/**
 * 每次搜索递增的序号。
 * 连按回车会同时发起好几个搜索，它们的 await / 定时器交错执行；
 * 只靠 token 比较不够——先完成的那次会把后一次正在用的定时器清掉，
 * 结果就是「连按几次回车后一条结果都没有」。序号是唯一可靠的判据：
 * 不是最新那一轮，任何回调都直接退出，且只清自己的定时器。
 */
let runSeq = 0

async function run(q: string, more = moreSources.value) {
  const text = q.trim()
  if (!text) return
  // 同样的词、同样的音源范围，正在搜就别再发起一次。
  // 连按回车会瞬间堆出好几个完整搜索任务，服务端并发被自己挤满，
  // 结果反而是「越按越慢、越按越空」。
  if (text === keyword.value && more === moreSources.value && audioQuality.quality.value === activeQuality && phase.value === 'searching') return
  stopPoll()
  const myRun = ++runSeq
  activeQuality = audioQuality.quality.value
  keyword.value = text
  tracks.value = []
  losslessCount.value = 0
  hiResCount.value = 0
  verifiedLosslessCount.value = 0
  degraded.value = false
  moreSources.value = more
  localStorage.setItem(MORE_KEY, more ? '1' : '0')
  phase.value = 'searching'
  const prefText = activeQuality === 'smart' ? '' : ` · 音质偏好：${qualityLabel(activeQuality)}（等全部结果后校验）`
  progressText.value = (more ? '正在并发搜索全部音源（含第三方站）' : '正在并发搜索各音源') + prefText + '…'

  try {
    const { token, sources } = await api.startSearch(text, more, activeQuality)
    // 这期间用户又搜了一次：这一轮作废
    if (myRun !== runSeq) return
    sourceCount.value = sources?.length ?? 0
    activeToken = token

    const myTimer = window.setInterval(pollOnce, 700)
    pollTimer = myTimer
    // 立刻先问一次：命中缓存时结果立刻就能上屏，不用白等一个轮询周期
    void pollOnce()

    async function pollOnce() {
      if (myRun !== runSeq) {
        window.clearInterval(myTimer)
        return
      }
      try {
        const data: SearchPayload = await api.searchResult(token)
        if (myRun !== runSeq) {
          window.clearInterval(myTimer)
          return
        }
        tracks.value = data.tracks || []
        const gotLossless = data.tracks?.filter((t) => t.lossless).length ?? 0
        losslessCount.value = data.lossless_count ?? data.lossless_got ?? gotLossless
        hiResCount.value = data.hires_count ?? data.tracks?.filter((t) => t.hi_res).length ?? 0
        verifiedLosslessCount.value = data.verified_lossless_count ?? data.tracks?.filter((t) => t.lossless_verified).length ?? 0
        if (data.status === 'running') {
          // 音源名后端已经换中文了；手机上列太长会折成四行，只报前三个 + 总数
          const waiting = (data.pending || []).filter(Boolean)
          const head = waiting.slice(0, 3).join('、')
          const extra = waiting.length > 3 ? ` 等 ${waiting.length} 个` : ''
          progressText.value = waiting.length
            ? `已找到 ${data.got ?? 0} 首 · 等待 ${head}${extra}`
            : `已找到 ${data.got ?? 0} 首…`
          return
        }
        window.clearInterval(myTimer)
        if (pollTimer === myTimer) pollTimer = undefined
        phase.value = 'done'
        const total = data.tracks?.length ?? 0
        const flac = data.tracks?.filter((t) => t.lossless).length ?? 0
        losslessCount.value = data.lossless_count ?? flac
        hiResCount.value = data.hires_count ?? (data.tracks?.filter((t) => t.hi_res).length ?? 0)
        verifiedLosslessCount.value = data.verified_lossless_count ?? (data.tracks?.filter((t) => t.lossless_verified).length ?? 0)
        degraded.value = Boolean((data as { degraded?: boolean }).degraded)
        if (degraded.value) {
          progressText.value = '音源暂时没响应，没有结果'
          useToast().push('音源被限流了，点「重试」再搜一次', true)
          return
        }
        const prefNote = activeQuality === 'smart' ? '智能' : qualityLabel(activeQuality)
        progressText.value = `命中 ${total} 条 · 已校验无损 ${verifiedLosslessCount.value} 条 · Hi-Res ${hiResCount.value} 条 · ${prefNote} · ${((data.elapsed_ms ?? 0) / 1000).toFixed(1)}s`
        useToast().push(`「${text}」命中 ${total} 条，已校验无损 ${verifiedLosslessCount.value} 条，Hi-Res ${hiResCount.value} 条`)
      } catch (err) {
        window.clearInterval(myTimer)
        if (pollTimer === myTimer) pollTimer = undefined
        phase.value = 'idle'
        useToast().push(`搜索失败：${(err as Error).message}`, true)
      }
    }
  } catch (err) {
    if (myRun !== runSeq) return
    phase.value = 'idle'
    useToast().push(`搜索失败：${(err as Error).message}`, true)
  }
}

function reset() {
  runSeq++ // 让还在跑的搜索全部作废
  stopPoll()
  activeToken = ''
  tracks.value = []
  keyword.value = ''
  phase.value = 'idle'
  progressText.value = ''
}

/** 「停止等待」：保留已经拿到的结果，不再等剩下的慢源 */
function cancel() {
  if (phase.value !== 'searching') return
  runSeq++
  stopPoll()
  activeToken = ''
  phase.value = 'done'
  const total = tracks.value.length
  const flac = tracks.value.filter((t) => t.lossless).length
  progressText.value = `已停止等待 · 现有 ${total} 条 · 无损 ${flac} 条`
}

/**
 * 把某一行的曲目换成匹配好的版本。
 *
 * 网易云/QQ 音乐这两个目录源回来的条目没有直链，点播时才会去配一个可播音源。
 * 配好之后把结果写回这一行，行上就会显示封面和 SQ，再点一次也不用重新匹配。
 */
function replace(id: string, fresh: Track) {
  const idx = tracks.value.findIndex((t) => t.id === id)
  if (idx < 0) return
  const next = tracks.value.slice()
  next[idx] = { ...fresh, id }
  tracks.value = next
}

export function useSearch() {
  /** 用当前关键词切换「更多音源」后重搜 */
  async function toggleMore() {
    if (!keyword.value) return
    await run(keyword.value, !moreSources.value)
  }

  /** 切换音质偏好；已有搜索词就立即用新偏好重搜，让用户看到不同档位的结果 */
  function setQuality(value: AudioQualityMode) {
    if (audioQuality.quality.value === value) return
    audioQuality.setQuality(value)
    if (keyword.value) void run(keyword.value, moreSources.value)
  }

  return {
    keyword,
    tracks,
    visible,
    phase,
    progressText,
    losslessCount,
    hiResCount,
    verifiedLosslessCount,
    quality: audioQuality.quality,
    qualityOptions: audioQuality.options,
    setQuality,
    onlyLossless,
    moreSources,
    sourceCount,
    sortBy,
    degraded,
    run,
    reset,
    cancel,
    toggleMore,
    replace,
  }
}
