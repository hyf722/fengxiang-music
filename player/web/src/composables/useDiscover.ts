import { shallowRef } from 'vue'
import { api } from '../api'
import type { Track } from '../api'

export interface DiscoverKeyword {
  keyword: string
  known: number
  lossless: number
}

export interface DiscoverGenre {
  name: string
  keyword: string
  tint: string
  ink: string
}

/** 动态排行榜：每榜前几首，可直接点播 */
export interface DiscoverChart {
  id: string
  name: string
  cover: string
  update_time: number
  tracks: Track[]
}

/** 动态推荐歌单（网易云公开歌单） */
export interface DiscoverRecommend {
  provider: string
  id: string
  name: string
  cover: string
  play_count: number
  track_count: number
  /** 歌单作者昵称，分类浏览时后端会带 */
  creator?: string
}

export interface DiscoverPlaylist {
  provider: string
  id: string
  name: string
  count: number
  cover: string
  label: string
}

export interface SourceInfo {
  key: string
  label: string
  latency: number
}

/**
 * 发现页数据：热门歌手 + 曲风 + 账号歌单 + 音源概况。
 * 只加载一次就缓存住，切页面回来不重复请求。
 */
export interface SodaCard {
  id: string
  title: string
  desc: string
  cover: string
  type: string
  /** 卡片来源：soda / netease；网页「汽水推荐」只展示 soda */
  provider?: string
}

const keywords = shallowRef<DiscoverKeyword[]>([])
const genres = shallowRef<DiscoverGenre[]>([])
const playlists = shallowRef<DiscoverPlaylist[]>([])
const charts = shallowRef<DiscoverChart[]>([])
const recommend = shallowRef<DiscoverRecommend[]>([])
const sources = shallowRef<SourceInfo[]>([])
/** 汽水推荐卡片（走 beta-luna 的 luna 接口，免签名） */
const sodaCards = shallowRef<SodaCard[]>([])
const loading = shallowRef(false)
const loaded = shallowRef(false)
const error = shallowRef<string | null>(null)

export function useDiscover() {
  async function load(force = false, serverRefresh = false) {
    if (loaded.value && !force) return
    loading.value = true
    error.value = null
    try {
      const data = await api.discover(serverRefresh)
      keywords.value = data.keywords || []
      genres.value = data.genres || []
      playlists.value = data.playlists || []
      charts.value = data.charts || []
      recommend.value = data.recommend || []
      sodaCards.value = data.soda || []
  sources.value = Object.entries(data.source_labels || {})
        .filter(([key]) => (data.sources || []).includes(key))
        .map(([key, label]) => ({ key, label, latency: data.source_latency?.[key] ?? 0 }))
        .sort((a, b) => a.latency - b.latency)
      loaded.value = true
    } catch (err) {
      error.value = (err as Error).message || '加载失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  /** 换一批：同时让后端刷新汽水推荐池，避免总看到同一组卡 */
  async function refresh() {
    await load(true, true)
  }

  return { keywords, genres, playlists, charts, recommend, sources, sodaCards, loading, error, load, refresh }
}
