import { computed, shallowRef } from 'vue'
import { api } from '../api'
import type { Track } from '../api'
import { useLocalPlaylists } from './useLocalPlaylists'
import { useToast } from './useToast'

/**
 * 汽水歌单的批量导入队列。
 *
 * 为什么要排队：汽水走分享页解析，一个歌单要逐首取详情，40 多首大概 50 秒，
 * 界面里同步等会让人以为卡死。放到后台一个个跑，关掉面板也不会中断。
 *
 * 只处理汽水链接；其它平台还是走原来那条「先拉曲目、再匹配音源」的路。
 */

const SODA_RE = /(qishui|douyin)\.com/i

export type JobState = 'waiting' | 'running' | 'done' | 'error'

export interface ImportJob {
  url: string
  state: JobState
  name?: string
  count?: number
  error?: string
}

const jobs = shallowRef<ImportJob[]>([])
const running = shallowRef(false)

const isSoda = (url: string) => SODA_RE.test(url)
const pushJob = (job: ImportJob) => {
  jobs.value = [...jobs.value, job]
}
const patch = (index: number, next: Partial<ImportJob>) => {
  jobs.value = jobs.value.map((j, i) => (i === index ? { ...j, ...next } : j))
}

export function useImportQueue() {
  const { push } = useToast()
  const localStore = useLocalPlaylists()

  const pending = computed(() => jobs.value.filter((j) => j.state === 'waiting' || j.state === 'running'))
  const progress = computed(() => ({
    total: jobs.value.length,
    done: jobs.value.filter((j) => j.state === 'done' || j.state === 'error').length,
    running: running.value,
  }))
  const busy = computed(() => pending.value.length > 0)

  async function run() {
    if (running.value) return
    running.value = true
    try {
      let guard = 0
      while (guard++ < 200) {
        const index = jobs.value.findIndex((j) => j.state === 'waiting')
        if (index < 0) break
        const job = jobs.value[index]
        patch(index, { state: 'running' })
        try {
          const res = await api.importPlaylist(job.url)
          if (res.provider === 'soda') {
            const tracks = (res.tracks as unknown as Track[]).filter((t) => t.url)
            if (!tracks.length) throw new Error('这个歌单解析出 0 首可播放的曲子')
            localStore.create(`${res.name}（汽水）`, tracks)
            patch(index, { state: 'done', name: res.name, count: tracks.length })
            push(`已导入《${res.name}》${tracks.length} 首`)
          } else {
            // 非汽水不该进来；真进来了也别丢数据
            patch(index, { state: 'error', error: '只支持汽水链接' })
          }
        } catch (err) {
          patch(index, { state: 'error', error: (err as Error).message })
          push(`《${job.url.slice(0, 28)}…》导入失败：${(err as Error).message}`, true)
        }
      }
    } finally {
      running.value = false
    }
  }

  /** 只把汽水链接塞进队列，返回被拒绝的非汽水链接，交给调用方走老路 */
  function enqueue(urls: string[]): string[] {
    const rejected: string[] = []
    const seen = new Set(jobs.value.map((j) => j.url))
    const fresh: ImportJob[] = []
    for (const raw of urls) {
      const url = raw.trim()
      if (!url) continue
      if (!isSoda(url)) {
        rejected.push(url)
        continue
      }
      if (seen.has(url)) continue
      seen.add(url)
      fresh.push({ url, state: 'waiting' })
    }
    if (fresh.length) {
      jobs.value = [...jobs.value, ...fresh]
      void run()
    }
    return rejected
  }

  function clearDone() {
    jobs.value = jobs.value.filter((j) => j.state === 'waiting' || j.state === 'running')
  }

  return { jobs, progress, busy, enqueue, clearDone }
}
