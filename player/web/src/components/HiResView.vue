<script setup lang="ts">
import { computed, onMounted } from 'vue'
import AppIcon from './AppIcon.vue'
import { coverUrl } from '../api'
import type { Track } from '../api'
import { useHiRes } from '../composables/useHiRes'
import { usePlayer } from '../composables/usePlayer'
import { useResolve } from '../composables/useResolve'
import { fmtDuration } from '../utils/format'

const { keyword, scope, tracks, phase, progress, error, elapsed, populated, start, setScope, retry } = useHiRes()
const player = usePlayer()
const resolve = useResolve()

const seeds = ['周杰伦', '林俊杰', '邓紫棋', '陈奕迅', '五月天', 'Taylor Swift']
const hiResCount = computed(() => tracks.value.filter((t) => t.hi_res).length)
const cdLosslessCount = computed(() => tracks.value.filter((t) => t.lossless_verified && !t.hi_res).length)
const searching = computed(() => phase.value === 'searching')
const emptyTitle = computed(() => {
  if (!keyword.value.trim()) return '输入歌曲或歌手，开始找高规格在线音乐'
  return scope.value === 'hires'
    ? `「${keyword.value}」暂时没有找到通过校验的 Hi-Res 在线音源`
    : `「${keyword.value}」暂时没有找到通过校验的真无损在线音源`
})

function play(t: Track) {
  void resolve.play(t, tracks.value)
}

onMounted(() => {
  // 首次进入自动跑一个示例；之后从内存状态恢复，不重复请求
  if (phase.value === 'idle' && !populated.value) void start()
})
</script>

<template>
  <div class="hires-page">
    <section class="hires-hero">
      <div class="hires-hero__copy">
        <span class="hires-kicker"><AppIcon name="wave" :size="15" /> HIGH-RES ONLINE</span>
        <h2>高规格在线音乐</h2>
        <p>从在线音源里直接寻找高规格曲目：读取文件头，验证真无损与真实采样率、位深，再按规格优先排列。不是把有损文件调大音量，也不给“标称无损”放水。</p>
        <div class="hires-facts">
          <span><b>FLAC</b> STREAMINFO</span>
          <span><b>WAV</b> PCM / float</span>
          <span><b>Hi-Res</b> 24bit / 高采样率</span>
        </div>
      </div>
      <div class="hires-scope" role="group" aria-label="高规格范围">
        <button :class="{ 'is-on': scope === 'hires' }" @click="setScope('hires')">
          <strong>仅 Hi-Res</strong><small>高于 CD 规格</small>
        </button>
        <button :class="{ 'is-on': scope === 'lossless' }" @click="setScope('lossless')">
          <strong>真无损</strong><small>CD 无损 + Hi-Res</small>
        </button>
      </div>
    </section>

    <section class="hires-search">
      <div class="hires-box">
        <AppIcon name="search" :size="17" />
        <input
          v-model="keyword"
          type="search"
          placeholder="输入歌曲、歌手或专辑，例如：周杰伦"
          aria-label="搜索高规格在线音乐"
          @keydown.enter="start()"
        />
        <button class="hires-go" :disabled="searching" @click="start()">
          {{ searching ? '校验中…' : scope === 'hires' ? '搜索 Hi-Res' : '搜索真无损' }}
        </button>
      </div>
      <div class="hires-seeds">
        <span>快速试试</span>
        <button v-for="s in seeds" :key="s" :disabled="searching" @click="start(s, scope)">{{ s }}</button>
      </div>
    </section>

    <section v-if="searching" class="hires-state hires-state--loading">
      <span class="hires-spin"></span>
      <div>
        <strong>{{ progress }}</strong>
        <p>正在等待在线音源返回并逐个读取真实音频头。音质优先需要多等几秒；{{ scope === 'hires' ? 'Hi-Res 音源本身更少见' : '只保留通过校验的真无损' }}。</p>
      </div>
    </section>

    <section v-else-if="error" class="hires-state">
      <AppIcon name="refresh" :size="20" />
      <div>
        <strong>{{ error }}</strong>
        <p>音源状态可能波动，可以重试，或换一个关键词。</p>
        <button class="hires-linkbtn" @click="retry()">重试</button>
      </div>
    </section>

    <section v-else-if="phase === 'done' && !tracks.length" class="hires-state">
      <AppIcon name="wave" :size="22" />
      <div>
        <strong>{{ emptyTitle }}</strong>
        <p v-if="scope === 'hires'">可以切到「真无损」看看 CD 及以上的已校验音源，或换一个歌手/歌曲关键词。</p>
        <p v-else>当前在线音源没有返回通过校验的真无损结果，换一个关键词或稍后重试试试。</p>
        <div class="hires-state__acts">
          <button v-if="scope === 'hires'" class="hires-linkbtn" @click="setScope('lossless')">切到真无损</button>
          <button v-else class="hires-linkbtn" @click="setScope('hires')">切到仅 Hi-Res</button>
          <button class="hires-linkbtn hires-linkbtn--dim" @click="retry()">重试</button>
        </div>
      </div>
    </section>

    <template v-else-if="tracks.length">
      <div class="hires-summary">
        <div>
          <strong>「{{ keyword }}」共 {{ tracks.length }} 首</strong>
          <span>Hi-Res {{ hiResCount }} 首 · CD 真无损 {{ cdLosslessCount }} 首 · {{ elapsed.toFixed(1) }}s</span>
        </div>
        <span class="hires-summary__sort">已按真实规格排序 · Hi-Res 优先</span>
      </div>
      <div class="hires-grid">
        <button
          v-for="(t, i) in tracks"
          :key="t.id"
          class="hires-card"
          :class="{ 'is-playing': player.current.value?.id === t.id && player.playing.value }"
          :title="`播放 ${t.title}`"
          @click="play(t)"
        >
          <span class="hires-card__no">{{ String(i + 1).padStart(2, '0') }}</span>
          <img v-if="t.cover" class="hires-cover" :src="coverUrl(t.cover)" alt="" loading="lazy" />
          <span v-else class="hires-cover hires-cover--ph"><AppIcon name="disc" :size="18" /></span>
          <span class="hires-card__body">
            <span class="hires-card__line">
              <span class="hires-card__title">{{ t.title }}</span>
              <span v-if="t.hi_res" class="tag-hires">Hi-Res</span>
              <span v-else-if="t.lossless_verified" class="tag-flac">SQ</span>
            </span>
            <span class="hires-card__artists">{{ t.artists || '未知歌手' }}</span>
            <span class="hires-card__spec">
              <b>{{ t.quality_label || (t.hi_res ? 'Hi-Res' : '已校验真无损') }}</b>
              <span>{{ t.source_label || t.matched_by }}</span>
            </span>
          </span>
          <span class="hires-card__side">
            <span class="hires-card__dur">{{ t.duration ? fmtDuration(t.duration) : '--:--' }}</span>
            <span class="hires-card__play"><AppIcon :name="player.current.value?.id === t.id && player.playing.value ? 'pause' : 'play'" :size="12" /></span>
          </span>
        </button>
      </div>
      <p class="hires-foot">校验基于文件头真实编码；不同在线音源的曲库与可用性会变化。{{
        scope === 'hires' ? '当前只展示高于 CD 规格的已校验 Hi-Res。' : '当前展示已校验 CD 无损及 Hi-Res，Hi-Res 排在前面。'
      }}</p>
    </template>
  </div>
</template>

<style scoped>
.hires-page { display: flex; flex-direction: column; gap: 16px; padding-bottom: 24px; }
.hires-hero {
  display: flex; justify-content: space-between; align-items: center; gap: 22px; flex-wrap: wrap;
  padding: 24px 26px; border-radius: var(--radius-lg, 16px);
  border: 1px solid color-mix(in srgb, #e0a63c 36%, var(--line));
  background:
    radial-gradient(circle at 92% 0%, rgba(224,166,60,.17), transparent 42%),
    linear-gradient(125deg, #1c1a15 0%, var(--bg-panel) 52%, #151719 100%);
}
.hires-hero__copy { max-width: 640px; }
.hires-kicker { display: inline-flex; align-items: center; gap: 6px; color: #e0a63c; font-size: 10px; letter-spacing: .13em; font-weight: 700; }
.hires-hero h2 { margin: 8px 0 7px; color: var(--text-1); font-size: 25px; font-weight: 700; letter-spacing: .01em; }
.hires-hero p { margin: 0; color: var(--text-3); font-size: 12.5px; line-height: 1.85; }
.hires-facts { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 14px; }
.hires-facts span { padding: 3px 8px; border: 1px solid rgba(224,166,60,.23); border-radius: 4px; background: rgba(224,166,60,.07); color: var(--text-4); font-size: 10px; }
.hires-facts b { color: #dcb36d; font-weight: 600; margin-right: 4px; }
.hires-scope { display: flex; gap: 8px; padding: 5px; border: 1px solid var(--line); border-radius: 12px; background: rgba(0,0,0,.16); flex: none; }
.hires-scope button { display: flex; flex-direction: column; align-items: flex-start; gap: 3px; min-width: 117px; padding: 9px 13px; border: 1px solid transparent; border-radius: 8px; background: transparent; color: var(--text-3); cursor: pointer; text-align: left; }
.hires-scope button strong { font-size: 12px; font-weight: 600; }
.hires-scope button small { font-size: 9.5px; color: var(--text-5); }
.hires-scope button:hover { color: var(--text-1); }
.hires-scope button.is-on { color: #eecc8c; background: rgba(224,166,60,.12); border-color: rgba(224,166,60,.38); }
.hires-scope button.is-on small { color: #b99e6d; }
.hires-search { display: flex; flex-direction: column; gap: 10px; }
.hires-box { display: flex; align-items: center; gap: 10px; padding: 5px 6px 5px 15px; border-radius: 14px; border: 1px solid var(--line); background: var(--bg-panel); color: var(--text-4); }
.hires-box:focus-within { border-color: rgba(224,166,60,.65); box-shadow: 0 0 0 3px rgba(224,166,60,.07); }
.hires-box input { flex: 1; min-width: 0; height: 36px; border: 0; outline: 0; background: transparent; color: var(--text-1); font-size: 13px; }
.hires-box input::placeholder { color: var(--text-5); }
.hires-go { height: 36px; padding: 0 18px; border: 0; border-radius: 9px; background: #d9a44e; color: #211a0d; font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap; }
.hires-go:hover { background: #e7b767; }
.hires-go:disabled { opacity: .55; cursor: default; }
.hires-seeds { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; color: var(--text-5); font-size: 11px; }
.hires-seeds button { padding: 4px 10px; border-radius: 999px; border: 1px solid var(--line); background: var(--bg-panel); color: var(--text-3); font-size: 11px; cursor: pointer; }
.hires-seeds button:hover { color: #eecc8c; border-color: rgba(224,166,60,.45); }
.hires-state { display: flex; align-items: flex-start; gap: 14px; min-height: 150px; padding: 22px 20px; border: 1px solid var(--line); border-radius: var(--radius-lg, 16px); background: var(--bg-panel); color: var(--text-4); }
.hires-state strong { display: block; color: var(--text-2); font-size: 13px; font-weight: 600; }
.hires-state p { margin: 6px 0 0; color: var(--text-4); font-size: 11.5px; line-height: 1.75; }
.hires-state--loading { border-color: rgba(224,166,60,.23); }
.hires-spin { width: 16px; height: 16px; margin-top: 2px; border: 2px solid rgba(224,166,60,.2); border-top-color: #e0a63c; border-radius: 50%; flex: none; animation: hires-spin .8s linear infinite; }
@keyframes hires-spin { to { transform: rotate(360deg); } }
.hires-state__acts { display: flex; gap: 8px; margin-top: 9px; }
.hires-linkbtn { padding: 5px 10px; border: 1px solid rgba(224,166,60,.4); border-radius: 6px; background: rgba(224,166,60,.08); color: #e5bd78; font-size: 11px; cursor: pointer; }
.hires-linkbtn:hover { background: rgba(224,166,60,.17); }
.hires-linkbtn--dim { color: var(--text-3); border-color: var(--line); background: transparent; }
.hires-summary { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; }
.hires-summary strong { color: var(--text-1); font-size: 13px; font-weight: 600; }
.hires-summary div > span { margin-left: 10px; color: var(--text-4); font-size: 11px; }
.hires-summary__sort { color: #bb9d67; font-size: 10.5px; }
.hires-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 9px; }
.hires-card { display: flex; align-items: center; gap: 10px; width: 100%; min-width: 0; padding: 10px 12px; text-align: left; border: 1px solid var(--line); border-radius: 12px; background: var(--bg-panel); cursor: pointer; transition: border-color .14s var(--ease), background .14s var(--ease), transform .14s var(--ease); }
.hires-card:hover { border-color: rgba(224,166,60,.45); background: var(--bg-hover); transform: translateY(-1px); }
.hires-card.is-playing { border-color: var(--brand); background: var(--brand-soft); }
.hires-card__no { width: 18px; flex: none; color: var(--text-5); font-family: var(--font-num); font-size: 10px; }
.hires-cover { width: 46px; height: 46px; flex: none; object-fit: cover; border-radius: 8px; border: 1px solid var(--line); background: var(--bg-hover); }
.hires-cover--ph { display: grid; place-items: center; color: var(--text-4); }
.hires-card__body { display: flex; flex-direction: column; gap: 2px; min-width: 0; flex: 1; }
.hires-card__line { display: flex; align-items: center; gap: 6px; min-width: 0; }
.hires-card__title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-1); font-size: 13px; font-weight: 600; }
.hires-card__artists { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-4); font-size: 11px; }
.hires-card__spec { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; margin-top: 2px; font-size: 10px; color: var(--text-5); }
.hires-card__spec b { color: #d6af6d; font-weight: 500; }
.hires-card__spec span { color: var(--text-5); }
.hires-card__side { display: flex; align-items: center; gap: 8px; flex: none; }
.hires-card__dur { color: var(--text-4); font-family: var(--font-num); font-size: 10.5px; }
.hires-card__play { display: grid; place-items: center; width: 27px; height: 27px; border: 1px solid rgba(224,166,60,.37); border-radius: 50%; color: #e0a63c; background: rgba(224,166,60,.06); }
.hires-card:hover .hires-card__play { background: #d9a44e; color: #211a0d; }
.hires-foot { margin: 2px 0 0; color: var(--text-5); font-size: 10.5px; line-height: 1.75; }
@media (max-width: 768px) {
  .hires-hero { padding: 18px 16px; gap: 16px; }
  .hires-hero h2 { font-size: 21px; }
  .hires-scope { width: 100%; }
  .hires-scope button { flex: 1; min-width: 0; }
  .hires-grid { grid-template-columns: 1fr; }
  .hires-box { padding-left: 11px; gap: 7px; }
  .hires-go { padding: 0 11px; font-size: 11px; }
  .hires-summary div > span { display: block; margin: 4px 0 0; }
}
</style>
