<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { shallowRef } from 'vue'
import { useLocalPlaylists } from '../composables/useLocalPlaylists'
import AppIcon from './AppIcon.vue'
import { useDiscover } from '../composables/useDiscover'
import type { DiscoverRecommend } from '../composables/useDiscover'
import { usePlayer } from '../composables/usePlayer'
import { useFavorites } from '../composables/useFavorites'
import { useResolve } from '../composables/useResolve'
import { useSearch } from '../composables/useSearch'
import { useToast } from '../composables/useToast'
import { api, coverUrl } from '../api'
import type { Track } from '../api'

const emit = defineEmits<{
  pick: [keyword: string]
  importUrl: []
  openPlaylist: [provider: string, id: string]
  openPublic: [provider: string, id: string, name: string]
  openHires: []
}>()

const { keywords, playlists, sources, sodaCards, loading, error, refresh } = useDiscover()

async function refreshSafe() {
  await refresh().catch(() => undefined)
}
const localStore = useLocalPlaylists()
const sharedLists = shallowRef<{ id: string; name: string; cover: string; trackCount: number; tracks: import('../api').Track[] }[]>([])

onMounted(async () => {
  try {
    const res = await api.sharedPlaylists()
    sharedLists.value = (res.playlists || []) as never
  } catch {
    /* 未登录或没人发布时保持空 */
  }
})

/** 取一份副本到「我的歌单」——这样每个客户端都能自己听、自己改 */
function copyShared(item: { id: string; name: string; tracks: import('../api').Track[] }) {
  const list = localStore.create(`${item.name}`, item.tracks)
  toast.push(`已添加《${item.name}》${list.tracks.length} 首到我的歌单`)
}
const player = usePlayer()
const resolve = useResolve()
const favs = useFavorites()
const search = useSearch()
const toast = useToast()

/** 实际会并发查询的音源数：开了「更多音源」就多 4 个 */
const sourceTotal = computed(() => sources.value.length + (search.moreSources.value ? 4 : 0))

/** 歌手卡片配色轮转：底色 + 字母色成对出现，避免一片灰 */
// 深色下的卡片底色：同色系低透明度 + 提亮文字色
const TINTS: [string, string][] = [
  ['rgba(232,104,95,.18)', '#ff8f86'],
  ['rgba(77,143,224,.18)', '#7fb3f0'],
  ['rgba(138,106,212,.18)', '#b39cf0'],
  ['rgba(255,92,114,.16)', '#ff8f9f'],
  ['rgba(224,160,44,.18)', '#f0bd63'],
  ['rgba(221,106,160,.18)', '#f090c0'],
  ['rgba(56,168,194,.18)', '#6fc9e0'],
  ['rgba(160,160,166,.14)', '#b9b9c0'],
  ['rgba(165,133,79,.18)', '#d3b277'],
]
const tint = (i: number) => TINTS[i % TINTS.length][0]
const ink = (i: number) => TINTS[i % TINTS.length][1]

/** 最近播放：取播放器记录的前 12 条 */
const recent = computed(() => player.history.value.slice(0, 12))

/** 随便听听：从歌手池里随机挑一个直接搜 */
function surprise() {
  const pool = keywords.value.length ? keywords.value.map((k) => k.keyword) : ['周杰伦']
  const kw = pool[Math.floor(Math.random() * pool.length)]
  emit('pick', kw)
}

function playRecent(track: (typeof recent.value)[number]) {
  // 走 resolve.play 而不是 player.playTrack：这首歌可能是旧记录，
  // 链接早就过期了，需要它那套「重匹配 / 换链」兜底。
  resolve.play(track, recent.value as never)
}

/**
 * 排行榜点播。
 *
 * 榜单只给平台侧 id，没有直链，所以这些曲目后端标了 unresolved —— 
 * resolve.play 会先匹配到可播版本再播，用户不用管。
 */
function playChartTrack(track: Track, chart: { tracks: Track[] }) {
  resolve.play(track, chart.tracks)
}

/** 发现歌单：按分类浏览 + 换一批 */
const PL_PAGE = 18
const plCats = ref<string[]>(['全部'])
const plCat = ref('全部')
const plList = ref<DiscoverRecommend[]>([])
const plLoading = ref(false)
const plHasMore = ref(true)
const plOffset = ref(0)
const plSection = ref<HTMLElement | null>(null)

async function fetchPage(cat: string, offset: number) {
  plLoading.value = true
  try {
    const res = await api.discoverPlaylists(cat, offset, PL_PAGE)
    plCats.value = res.cats?.length ? res.cats : plCats.value
    // 换一批直接替换当前这批（之前是往后 append，用户在首屏看不出来变化）
    if (res.playlists.length) plList.value = res.playlists
    plOffset.value = offset + res.playlists.length
    plHasMore.value = res.playlists.length > 0
  } catch (err) {
    toast.push(`加载歌单失败：${(err as Error).message}`, true)
    plHasMore.value = false
  } finally {
    plLoading.value = false
  }
}

function switchCat(cat: string) {
  if (cat === plCat.value) return
  plCat.value = cat
  plList.value = []
  plOffset.value = 0
  plHasMore.value = true
  void fetchPage(cat, 0)
}

function loadMore() {
  if (plLoading.value) return
  void fetchPage(plCat.value, plOffset.value).then(() => {
    // 替换后回到本区块顶部，保证用户看到的是新的一批
    plSection.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  })
}

/** 点歌单：进详情页看曲目，不直接播 */
function openPlaylist(item: DiscoverRecommend) {
  emit('openPublic', item.provider, item.id, item.name)
}

onMounted(() => {
  void fetchPage(plCat.value, 0)
})

/** 播放量：1.2 亿 / 4521 万 */
function fmtCount(n: number): string {
  if (!n) return ''
  if (n >= 100000000) return `${(n / 100000000).toFixed(1)} 亿`
  if (n >= 10000) return `${Math.round(n / 10000)} 万`
  return String(n)
}
</script>

<template>
  <div class="discover">
    <!-- 顶部：随便听听 + 统计 -->
    <section class="hero">
      <div class="hero__text">
        <h2 class="hero__title">今天想听点什么</h2>
        <p class="hero__sub">
          同时搜 {{ sourceTotal }} 个音源，不需要会员也能听无损
          <template v-if="favs.count.value">· 已收藏 {{ favs.count.value }} 首</template>
        </p>
      </div>
      <div class="hero__actions">
        <button class="btn btn--primary hero__btn" @click="surprise">
          <AppIcon name="play" :size="14" />随便听听
        </button>
        <button class="btn hero__btn" @click="emit('importUrl')">
          <AppIcon name="cloud" :size="14" />导入歌单
        </button>
        <button class="btn hero__btn hires-entry" title="高规格在线音乐：真无损 / Hi-Res，通过真实文件头校验" @click="emit('openHires')">
          <AppIcon name="wave" :size="14" />高规格在线音乐
        </button>
      </div>
    </section>

    <p v-if="error" class="pl-msg">
      发现页加载失败：{{ error }}
      <button class="more more--inline" :disabled="loading" @click="refreshSafe">重试</button>
    </p>

    <!-- 发现歌单：按分类浏览，点开先看曲目列表 -->
    <section ref="plSection" class="block">
      <div class="block__head">
        <h2 class="block__title">发现歌单</h2>
        <p class="block__hint">按分类挑，点开看曲目再决定播不播</p>
      </div>

      <div class="cats">
        <button
          v-for="c in plCats"
          :key="c"
          class="cat"
          :class="{ 'cat--on': c === plCat }"
          @click="switchCat(c)"
        >{{ c }}</button>
      </div>

      <p v-if="plLoading && !plList.length" class="pl-msg">正在加载歌单…</p>
      <p v-else-if="!plList.length" class="pl-msg">这个分类暂时没有歌单</p>
      <div v-else class="grid">
        <button v-for="r in plList" :key="r.id" class="tile" @click="openPlaylist(r)">
          <span class="tile__cover">
            <img v-if="r.cover" :src="coverUrl(r.cover)" alt="" loading="lazy" />
            <span v-else class="tile__ph"><AppIcon name="list" :size="20" /></span>
            <span class="tile__count">
              <AppIcon name="play" :size="11" />{{ fmtCount(r.play_count) || '0' }}
            </span>
          </span>
          <span class="tile__name ellipsis">{{ r.name }}</span>
          <span class="tile__sub ellipsis">
            {{ r.track_count }} 首{{ r.creator ? ` · ${r.creator}` : '' }}
          </span>
        </button>
      </div>

      <div v-if="plHasMore && plList.length" class="more-row">
        <button class="more" :disabled="plLoading" @click="loadMore">
          {{ plLoading ? '加载中…' : '换一批' }}
        </button>
      </div>
    </section>

    <!-- 公共歌单：管理员发布的，点一下取一份副本 -->
    <section v-if="sharedLists.length" class="block">
      <div class="block__head">
        <h2 class="block__title">公共歌单</h2>
        <p class="block__hint">管理员挑选的 · 点一下添加到我的歌单</p>
      </div>
      <div class="shelf">
        <button v-for="s in sharedLists" :key="s.id" class="tile" @click="copyShared(s)">
          <span class="tile__cover">
            <img v-if="s.cover" :src="coverUrl(s.cover)" alt="" loading="lazy" />
            <span v-else class="tile__ph"><AppIcon name="list" :size="20" /></span>
            <span class="tile__count"><AppIcon name="play" :size="11" />{{ s.trackCount || s.tracks.length }}</span>
          </span>
          <span class="tile__name ellipsis">{{ s.name }}</span>
          <span class="tile__sub ellipsis">{{ s.tracks.length }} 首</span>
        </button>
      </div>
    </section>

    <!-- 推荐歌单：汽水 / 网易云混合，播放走多源匹配 -->
    <section v-if="sodaCards.length" class="block">
      <div class="block__head block__head--row">
        <div>
          <h2 class="block__title">推荐歌单</h2>
          <p class="block__hint">来自汽水 / 网易云 · 点开用免费音源播放</p>
        </div>
        <button class="more more--inline" :disabled="loading" @click="refreshSafe">
          {{ loading ? '刷新中…' : '换一批' }}
        </button>
      </div>
      <div class="shelf">
        <button
          v-for="c in sodaCards"
          :key="c.id"
          class="tile"
          @click="emit('openPublic', c.provider || 'soda', c.id, c.title)"
        >
          <span class="tile__cover">
            <img v-if="c.cover" :src="coverUrl(c.cover)" alt="" loading="lazy" />
            <span v-else class="tile__ph"><AppIcon name="list" :size="20" /></span>
          </span>
          <span class="tile__name ellipsis">{{ c.title }}</span>
          <span class="tile__sub ellipsis">{{ c.desc || '汽水推荐' }}</span>
        </button>
      </div>
    </section>

    <!-- 最近播放 -->
    <section v-if="recent.length" class="block">
      <div class="block__head">
        <h2 class="block__title">最近播放</h2>
        <p class="block__hint">{{ recent.length }} 首，点封面接着放</p>
      </div>
      <div class="shelf">
        <button v-for="t in recent" :key="t.id" class="tile" @click="playRecent(t)">
          <span class="tile__cover">
            <img v-if="t.cover" :src="coverUrl(t.cover)" alt="" loading="lazy" />
            <span v-else class="tile__ph"><AppIcon name="disc" :size="20" /></span>
            <span class="tile__play"><AppIcon name="play" :size="16" /></span>
          </span>
          <span class="tile__name ellipsis">{{ t.title }}</span>
          <span class="tile__sub ellipsis">{{ t.artists }}</span>
        </button>
      </div>
    </section>

    <!-- 我绑定的账号里的歌单 -->
    <section v-if="playlists.length" class="block">
      <div class="block__head">
        <h2 class="block__title">我的歌单</h2>
        <p class="block__hint">来自已绑定的平台，点开可读曲目</p>
      </div>
      <div class="shelf">
        <button
          v-for="p in playlists"
          :key="`${p.provider}-${p.id}`"
          class="tile"
          @click="emit('openPlaylist', p.provider, p.id)"
        >
          <span class="tile__cover">
            <img v-if="p.cover" :src="coverUrl(p.cover)" alt="" loading="lazy" />
            <span v-else class="tile__ph"><AppIcon name="list" :size="20" /></span>
            <span class="tile__play"><AppIcon name="play" :size="16" /></span>
          </span>
          <span class="tile__name ellipsis">{{ p.name }}</span>
          <span class="tile__sub">{{ p.count }} 首 · {{ p.label }}</span>
        </button>
      </div>
    </section>

    <!-- 音源状态 -->
    <section class="block">
      <div class="block__head">
        <h2 class="block__title">接入的音源</h2>
        <p class="block__hint">同时并发查询，先到的先上架</p>
      </div>
      <div class="sources">
        <span v-for="s in sources" :key="s.key" class="source">
          <span class="source__dot" :class="{ 'source__dot--slow': s.latency > 30 }"></span>
          <span class="source__label">{{ s.label }}</span>
          <span class="source__lat">{{ s.latency > 30 ? '较慢' : s.latency ? `${s.latency.toFixed(0)}s` : '—' }}</span>
        </span>
      </div>
      <p class="tips">
        汽水音乐的歌单可以整单导入：App 里「分享 → 复制链接」，点上面的「导入歌单」粘进来即可。
      </p>
    </section>
  </div>
</template>

<style scoped>
.discover { display: flex; flex-direction: column; gap: 30px; }

/* 顶部横幅 */
.hero {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 22px 24px;
  border-radius: var(--radius-lg);
  background: linear-gradient(120deg,
    color-mix(in srgb, var(--brand) 22%, transparent) 0%,
    color-mix(in srgb, var(--brand-deep) 14%, transparent) 55%,
    color-mix(in srgb, var(--brand) 6%, transparent) 100%), var(--bg-panel);
  border: 1px solid color-mix(in srgb, var(--brand) 20%, transparent);
  border: 1px solid var(--line-soft);
}
.hero__title { margin: 0; font-size: 20px; font-weight: 600; color: var(--text-1); }
.hero__sub { margin: 6px 0 0; font-size: 12px; color: var(--text-4); }
.hero__actions { display: flex; gap: 10px; flex: none; }
.hero__btn { height: 34px; }
.hires-entry { color: #e5ba74; border-color: rgba(224,166,60,.46); background: rgba(224,166,60,.07); }
.hires-entry:hover { color: #211a0d; background: #d9a44e; border-color: #d9a44e; }

/* 手机上横幅改成上下排：文字一行、按钮一行，别把标题挤成竖排 */
@media (max-width: 768px) {
  .hero {
    flex-direction: column;
    align-items: stretch;
    gap: 14px;
    padding: 18px 16px;
  }
  .hero__title { font-size: 18px; }
  .hero__sub { max-width: 100%; }
  .hero__actions { flex: none; }
  .hero__actions .hero__btn { flex: 1; justify-content: center; }

  /* 卡片在手机上小一号，一屏两列半，看得出还能往右滑 */
  .grid { grid-template-columns: repeat(auto-fill, minmax(108px, 1fr)); gap: 12px; }
  .card__name { font-size: 12px; }
  .card__stat { font-size: 10px; }
}

.block__head { margin-bottom: 14px; }
.block__head--row {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
}
.block__head--row .block__hint { margin-bottom: 0; }

/* 发现歌单：分类胶囊 + 网格 */
.cats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 16px;
}
.cat {
  height: 28px;
  padding: 0 14px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--bg-panel);
  color: var(--text-3);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.16s var(--ease);
}
.cat:hover { border-color: var(--brand); color: var(--brand); }
.cat--on {
  background: var(--brand);
  border-color: var(--brand);
  color: var(--on-brand);
  font-weight: 500;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(132px, 1fr));
  gap: 16px 14px;
}
.pl-msg {
  margin: 18px 0;
  font-size: 12px;
  color: var(--text-4);
}
.more-row { display: flex; justify-content: center; margin-top: 18px; }
.more {
  height: 32px;
  padding: 0 22px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--bg-panel);
  color: var(--text-3);
  font-size: 12.5px;
  cursor: pointer;
  transition: all 0.16s var(--ease);
}
.more:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.more:disabled { opacity: 0.6; cursor: default; }
.more--inline { height: 28px; padding: 0 14px; flex: none; }
/* 封面右下角的播放量 */
.tile__count {
  position: absolute;
  right: 6px;
  bottom: 6px;
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 1px 6px;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.5);
  color: #fff;
  font-size: 10.5px;
  line-height: 1.6;
  backdrop-filter: blur(4px);
}.block__title { margin: 0; font-size: 17px; color: var(--text-1); font-weight: 600; }
.block__hint { margin: 5px 0 0; font-size: 12px; color: var(--text-4); }

/* 排行榜 */
.charts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 14px;
  margin-top: 14px;
}
.chart {
  background: var(--bg-panel);
  border: 1px solid var(--line-soft);
  border-radius: 12px;
  padding: 12px 12px 6px;
}
.chart__head { display: flex; align-items: center; gap: 9px; margin-bottom: 8px; }
.chart__cover {
  width: 30px;
  height: 30px;
  border-radius: 7px;
  object-fit: cover;
  flex: none;
}
.chart__cover--ph {
  display: grid;
  place-items: center;
  background: var(--bg-sunken);
  color: var(--text-5);
}
.chart__name { font-size: 13px; font-weight: 600; color: var(--text-1); }
.chart__list { list-style: none; margin: 0; padding: 0; }
.chart__row {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 34px;
  padding: 0 4px;
  border-radius: 6px;
  font-size: 12px;
  cursor: pointer;
}
.chart__row:hover { background: var(--bg-hover); }
.chart__idx {
  width: 15px;
  flex: none;
  text-align: right;
  color: var(--text-5);
  font-family: var(--font-num);
}
.chart__row:nth-child(-n + 3) .chart__idx { color: var(--brand); font-weight: 600; }
.chart__title { color: var(--text-2); min-width: 0; flex: 1; }
.chart__artist { color: var(--text-5); flex: none; max-width: 42%; }

@media (max-width: 768px) {
  .charts { grid-template-columns: 1fr; }
}

/* 曲风胶囊 */
.genres { display: flex; flex-wrap: wrap; gap: 10px; }
.genre {
  height: 34px;
  padding: 0 18px;
  border: 0;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: transform 0.16s var(--ease), box-shadow 0.16s var(--ease);
}
.genre:hover { transform: translateY(-1px); box-shadow: var(--shadow-sm); }

/* 横向卡片轨道（最近播放 / 我的歌单）
   scrollbar-width:thin 会让 Chrome 退回原生滚动条（带箭头、粗），
   这里改用 webkit 伪元素：平时透明，鼠标进到轨道上才浮现 */
.shelf {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: 132px;
  gap: 14px;
  overflow-x: auto;
  padding-bottom: 2px;
  scrollbar-width: auto;
}
.shelf::-webkit-scrollbar { height: 6px; }
.shelf::-webkit-scrollbar-track { background: transparent; }
.shelf::-webkit-scrollbar-thumb {
  background: #2f2f2f;
  border-radius: 6px;
  transition: background 0.18s var(--ease);
}
.shelf:hover::-webkit-scrollbar-thumb { background: #484848; }
.shelf::-webkit-scrollbar-thumb:hover { background: #5a5a5a; }
.tile {
  display: flex;
  flex-direction: column;
  gap: 7px;
  border: 0;
  background: none;
  padding: 0;
  text-align: left;
  cursor: pointer;
  min-width: 0;
}
.tile__cover {
  position: relative;
  width: 132px;
  height: 132px;
  border-radius: var(--radius);
  overflow: hidden;
  background: var(--bg-hover);
  border: 1px solid var(--line);
}
.tile__cover img { width: 100%; height: 100%; object-fit: cover; }
.tile__ph { display: grid; place-items: center; width: 100%; height: 100%; color: var(--text-5); }
.tile__play {
  position: absolute;
  right: 8px;
  bottom: 8px;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: rgba(0, 0, 0, 0.5);
  color: #fff;
  display: grid;
  place-items: center;
  opacity: 0;
  transform: scale(0.85);
  transition: opacity 0.18s var(--ease), transform 0.18s var(--ease);
}
.tile:hover .tile__play { opacity: 1; transform: scale(1); }
.tile__name { font-size: 12px; color: var(--text-2); }
.tile__sub { font-size: 11px; color: var(--text-5); }

/* QQ音乐式的圆形歌手卡片 */
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 16px; }
.card {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 18px 12px 14px;
  border: 0;
  border-radius: var(--radius);
  cursor: pointer;
  overflow: hidden;
  transition: transform 0.2s var(--ease), box-shadow 0.2s var(--ease);
}
.card:hover { transform: translateY(-2px); box-shadow: var(--shadow); }
.card__avatar {
  width: 76px;
  height: 76px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 30px;
  font-weight: 600;
  background: var(--bg-panel);
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.07);
}
.card__play {
  position: absolute;
  top: 18px;
  right: calc(50% - 46px);
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: rgba(0, 0, 0, 0.45);
  color: #fff;
  display: grid;
  place-items: center;
  opacity: 0;
  transform: scale(0.8);
  transition: opacity 0.18s var(--ease), transform 0.18s var(--ease);
}
.card:hover .card__play { opacity: 1; transform: scale(1); }
.card__name { font-size: 13px; color: var(--text-2); font-weight: 500; }
.card__stat { font-size: 11px; color: var(--text-4); }
.card--skeleton {
  height: 154px;
  background: linear-gradient(90deg, #f2f2f2, #f8f8f8, #f2f2f2);
  background-size: 200% 100%;
  animation: shimmer 1.4s linear infinite;
  pointer-events: none;
}
@keyframes shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}

.sources { display: flex; flex-wrap: wrap; gap: 8px; }
.source {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 7px 14px;
  border-radius: 999px;
  background: var(--bg-panel);
  border: 1px solid var(--line);
  font-size: 12px;
  color: var(--text-3);
}
.source__dot { width: 6px; height: 6px; border-radius: 50%; background: var(--brand); }
.source__dot--slow { background: var(--text-5); }
.source__lat { color: var(--text-5); font-size: 11px; }

.tips { margin: 12px 0 0; font-size: 11px; line-height: 1.7; color: var(--text-5); }
.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
