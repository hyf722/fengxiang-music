import { shallowRef } from 'vue'
import { api } from '../api'
import type { Track } from '../api'

/** 「高规格在线音乐」入口的数据管理。与普通搜索分开，避免切换页面时冲掉用户原来的搜索结果。 */
export type HiResScope = 'hires' | 'lossless'

const KEYWORD_KEY = 'nightdeck.hiresKeyword'
const SCOPE_KEY = 'nightdeck.hiresScope'
const DEFAULT_KEYWORD = '周杰伦'

function loadKeyword(): string {
  try {
    return localStorage.getItem(KEYWORD_KEY) || DEFAULT_KEYWORD
  } catch {
    return DEFAULT_KEYWORD
  }
}

function loadScope(): HiResScope {
  try {
    return localStorage.getItem(SCOPE_KEY) === 'lossless' ? 'lossless' : 'hires'
  } catch {
    return 'hires'
  }
}

const keyword = shallowRef(loadKeyword())
const scope = shallowRef<HiResScope>(loadScope())
const tracks = shallowRef<Track[]>([])
const phase = shallowRef<'idle' | 'searching' | 'done'>('idle')
const progress = shallowRef('')
const error = shallowRef('')
const elapsed = shallowRef(0)
const populated = shallowRef(false)

let runSeq = 0
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

async function start(term = keyword.value, nextScope = scope.value) {
  const text = term.trim()
  if (!text) return
  const myRun = ++runSeq
  keyword.value = text
  scope.value = nextScope
  try {
    localStorage.setItem(KEYWORD_KEY, text)
    localStorage.setItem(SCOPE_KEY, nextScope)
  } catch {
    /* 隐私模式里无法写 localStorage，不影响本次搜索 */
  }
  phase.value = 'searching'
  populated.value = true
  tracks.value = []
  error.value = ''
  elapsed.value = 0
  progress.value = nextScope === 'hires' ? '正在寻找并通过文件头校验 Hi-Res 音源…' : '正在寻找并通过文件头校验真无损音源…'
  try {
    const { token } = await api.startSearch(text, false, nextScope)
    const startedAt = performance.now()
    for (let i = 0; i < 100; i++) {
      await sleep(700)
      if (myRun !== runSeq) return
      const data = await api.searchResult(token)
      if (myRun !== runSeq) return
      tracks.value = data.tracks || []
      elapsed.value = data.elapsed_ms != null ? data.elapsed_ms / 1000 : (performance.now() - startedAt) / 1000
      if (data.status === 'done') {
        phase.value = 'done'
        if (data.degraded) error.value = '在线音源暂时没响应，可以点击重试'
        else {
          const hi = tracks.value.filter((t) => t.hi_res).length
          progress.value = `找到 ${tracks.value.length} 首 · Hi-Res ${hi} 首 · 已校验真无损 ${tracks.value.filter((t) => t.lossless_verified).length} 首 · ${elapsed.value.toFixed(1)}s`
        }
        return
      }
      progress.value = `正在校验真实规格… 已有 ${tracks.value.length} 首候选`
    }
    if (myRun === runSeq) {
      phase.value = 'done'
      error.value = '搜索超时，可以点击重试'
    }
  } catch (err) {
    if (myRun !== runSeq) return
    phase.value = 'done'
    error.value = (err as Error).message || '搜索失败'
  }
}

function setScope(next: HiResScope) {
  if (next === scope.value) return
  scope.value = next
  try {
    localStorage.setItem(SCOPE_KEY, next)
  } catch {
    /* ignore */
  }
  if (populated.value && keyword.value.trim()) void start(keyword.value, next)
}

function retry() {
  void start(keyword.value, scope.value)
}

export function useHiRes() {
  return { keyword, scope, tracks, phase, progress, error, elapsed, populated, start, setScope, retry }
}
