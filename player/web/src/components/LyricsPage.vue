<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import ProgressBar from './ProgressBar.vue'
import { usePlayer } from '../composables/usePlayer'
import { useToast } from '../composables/useToast'
import { useFavorites } from '../composables/useFavorites'
import { useVersions } from '../composables/useVersions'
import { api, coverUrl } from '../api'
import type { LrcLine, Track } from '../api'
import { activeLyricIndex, fmtTime } from '../utils/format'
import { useSwipe } from '../composables/useSwipe'

const show = defineModel<boolean>({ default: false })
const player = usePlayer()
const { isFav, toggle } = useFavorites()
const versions = useVersions()
const { push } = useToast()
const listRef = ref<HTMLElement | null>(null)

/**
 * 播放页手势（对齐 QQ 音乐）。
 *
 *  - 下滑：收起播放页（QQ 音乐的标准手势）
 *  - 右滑：同样收起（安卓「返回上一页」的直觉动作）
 *  - 左滑：下一首
 *
 * 只认明确的单一方向，斜着划不会误触。
 */
const narrow = ref(typeof window !== 'undefined' ? window.innerWidth <= 768 : false)
const { handlers: swipeHandlers } = useSwipe(
  (dir) => {
    if (dir === 'down' || dir === 'right') show.value = false
    else if (dir === 'left') player.playNext()
  },
  { minDistance: 80 },
)

/** 源里没带歌词时，按歌名+歌手去补一次，结果按「歌名::歌手」缓存 */
const fetched = ref<Record<string, LrcLine[]>>({})
const fetching = ref(false)

const currentTrack = computed(() => player.current.value)
const cacheKey = computed(() =>
  currentTrack.value ? `${currentTrack.value.title}::${currentTrack.value.artists}` : '',
)

const lines = computed<LrcLine[]>(() => {
  const own = currentTrack.value?.lrc || []
  if (own.length) return own
  return fetched.value[cacheKey.value] || []
})

const idx = computed(() => activeLyricIndex(lines.value, player.time.value))

/** 高清封面：先用源里的图顶着，查到网易云大图后替换 */
const hdCovers = ref<Record<string, string>>({})
const cover = computed(() => {
  const t = currentTrack.value
  if (!t) return ''
  return hdCovers.value[cacheKey.value] || (t.cover ? coverUrl(t.cover) : '')
})

// 打开歌词页时顺手查一次大图
watch(
  [cacheKey, show],
  async () => {
    if (!show.value) return
    const t = currentTrack.value
    if (!t || hdCovers.value[cacheKey.value]) return
    try {
      const res = await api.artwork(t.title, t.artists, t.origin_album_mid || '', 700)
      if (res.url) hdCovers.value = { ...hdCovers.value, [cacheKey.value]: res.url }
    } catch {
      /* 拿不到就用原图 */
    }
  },
  { immediate: true },
)

watch(
  [cacheKey, () => (currentTrack.value?.lrc || []).length, show],
  async () => {
    if (!show.value || fetching.value) return
    const track = currentTrack.value
    if (!track || (track.lrc || []).length) return
    if (fetched.value[cacheKey.value]) return
    fetching.value = true
    try {
      const res = await api.lyric(track.title, track.artists)
      fetched.value = { ...fetched.value, [cacheKey.value]: res.lrc || [] }
      if (!res.lrc?.length) push('这首没找到歌词')
    } catch {
      fetched.value = { ...fetched.value, [cacheKey.value]: [] }
    } finally {
      fetching.value = false
    }
  },
  { immediate: true },
)

function scrollLineIntoView(i: number, smooth = true) {
  const box = listRef.value
  if (!box || i < 0) return
  const el = box.querySelector<HTMLElement>(`[data-i="${i}"]`)
  if (!el) return
  // 只滚歌词容器，不能用 scrollIntoView：它会把 fixed 的 .page 也滚走，
  // 手机上表现为关闭按钮被顶到屏幕外、封面被裁掉。
  const top = el.getBoundingClientRect().top - box.getBoundingClientRect().top +
    box.scrollTop - (box.clientHeight - el.clientHeight) / 2
  box.scrollTo({ top: Math.max(0, top), behavior: smooth ? 'smooth' : 'auto' })
}

watch(idx, async (i) => {
  if (!show.value || i < 0) return
  await nextTick()
  scrollLineIntoView(i)
})

// 打开时把当前行滚到中间，并确保 .page 自身没有被历史滚动位置带偏
watch(show, async (on) => {
  if (!on) return
  await nextTick()
  const page = listRef.value?.closest('.page') as HTMLElement | null
  page?.scrollTo({ top: 0 })
  scrollLineIntoView(idx.value, false)
})

function jump(t: number) {
  const dur = player.duration.value
  if (dur) player.seek(t / dur)
}

function onKey(e: KeyboardEvent) {
  if (!show.value) return
  if (e.key === 'Escape') show.value = false
}
watch(show, (on) => {
  if (on) window.addEventListener('keydown', onKey)
  else window.removeEventListener('keydown', onKey)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="page">
      <div v-if="show" class="page" v-on="narrow ? swipeHandlers : {}">
        <!-- 背景：模糊放大的封面 + 压暗，QQ音乐播放页的做法 -->
        <div class="bg" :style="cover ? { backgroundImage: `url(${cover})` } : {}"></div>
        <div class="scrim"></div>

        <button class="close" title="收起 (Esc)" @click="show = false">
          <AppIcon name="close" :size="18" />
        </button>

        <div class="stage">
          <!-- 左：唱片 + 曲目信息 -->
          <aside class="left">
            <div class="disc" :class="{ 'disc--spin': player.playing.value }">
              <img v-if="cover" :src="cover" alt="" />
              <div v-else class="disc__ph"><AppIcon name="disc" :size="52" /></div>
              <span class="disc__hole"></span>
            </div>

            <h1 class="title">{{ currentTrack?.title || '未在播放' }}</h1>
            <p class="artist">{{ currentTrack?.artists }}</p>

            <div class="tags">
              <span v-if="currentTrack?.hi_res" class="tag-lossless" :title="currentTrack?.quality_label">
                Hi-Res {{ currentTrack?.quality_label?.replace(/^Hi-Res\s*/, '') }}
              </span>
              <span v-else-if="currentTrack?.lossless_verified" class="tag-lossless" :title="currentTrack?.quality_label">
                无损 {{ currentTrack?.quality_label?.replace(/^无损\s*/, '') }}
              </span>
              <span v-else-if="currentTrack?.lossless" class="tag-lossless">无损（未校验）</span>
              <span v-if="currentTrack" class="tag-plain">{{ currentTrack.matched_by || currentTrack.source_label }}</span>
            </div>

            <div class="actions">
              <button
                v-if="currentTrack"
                class="fav"
                :class="{ 'fav--on': isFav(currentTrack) }"
                @click="toggle(currentTrack as Track)"
              >
                <AppIcon :name="isFav(currentTrack) ? 'heart-fill' : 'heart'" :size="15" />
                {{ isFav(currentTrack) ? '已喜欢' : '喜欢' }}
              </button>

              <button
                v-if="currentTrack && versions.hasAlternatives(currentTrack)"
                class="fav"
                @click="versions.showVersionPicker(currentTrack as Track)"
              >
                <AppIcon name="repeat" :size="14" />
                其他版本
              </button>
            </div>
          </aside>

          <!-- 右：歌词 -->
          <section class="right">
            <div v-if="fetching" class="state">正在补歌词…</div>
            <div v-else-if="lines.length" ref="listRef" class="lines">
              <p
                v-for="(line, i) in lines"
                :key="i"
                class="line"
                :class="{ 'line--now': i === idx, 'line--past': i < idx }"
                :data-i="i"
                @click="jump(line.t)"
              >
                {{ line.text || '♪' }}
              </p>
            </div>
            <div v-else class="state">
              <AppIcon name="disc" :size="26" />
              <p>暂无歌词</p>
            </div>
          </section>
        </div>

        <!-- 底部：进度 + 控制 -->
        <footer class="bar">
          <div class="bar__time">{{ fmtTime(player.time.value) }}</div>
          <ProgressBar :value="player.progress.value" :disabled="!currentTrack" @seek="player.seek($event)" />
          <div class="bar__time">{{ fmtTime(player.duration.value) }}</div>

          <div class="bar__controls">
            <button class="ctl" title="上一首" @click="player.playPrev()">
              <AppIcon name="prev" :size="20" />
            </button>
            <button class="ctl ctl--main" @click="player.toggle()">
              <AppIcon :name="player.playing.value ? 'pause' : 'play'" :size="22" />
            </button>
            <button class="ctl" title="下一首" @click="player.playNext()">
              <AppIcon name="next" :size="20" />
            </button>
          </div>
        </footer>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.page {
  position: fixed;
  inset: 0;
  z-index: 940;
  display: flex;
  flex-direction: column;
  background: #17181a;
  overflow: hidden;
}

/* 背景：同一张封面放大 + 强模糊，只当作色块用 */
.bg {
  position: absolute;
  inset: -60px;
  background-position: center;
  background-size: cover;
  filter: blur(72px) saturate(1.9) brightness(0.62);
  transform: scale(1.2);
  transform-origin: center;
}
.scrim {
  position: absolute;
  inset: 0;
  background:
    radial-gradient(130% 90% at 18% 6%, rgba(0, 0, 0, 0.16), transparent 62%),
    linear-gradient(180deg, rgba(18, 19, 21, 0.32), rgba(18, 19, 21, 0.8));
}

.close {
  position: absolute;
  top: 22px;
  right: 26px;
  z-index: 3;
  width: 34px;
  height: 34px;
  border: 0;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.1);
  color: rgba(255, 255, 255, 0.82);
  display: grid;
  place-items: center;
  cursor: pointer;
  backdrop-filter: blur(6px);
  transition: background 0.16s var(--ease), color 0.16s var(--ease);
}
.close:hover { background: rgba(255, 255, 255, 0.2); color: #fff; }

.stage {
  position: relative;
  z-index: 2;
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(300px, 40%) minmax(0, 1fr);
  gap: 6vw;
  align-items: center;
  padding: 4vh 8vw 0;
}

/* ---- 左：唱片 ---- */
.left { display: flex; flex-direction: column; align-items: center; text-align: center; min-width: 0; }

.disc {
  position: relative;
  width: min(26vw, 300px);
  height: min(26vw, 300px);
  border-radius: 50%;
  overflow: hidden;
  background: #26282c;
  display: grid;
  place-items: center;
  box-shadow:
    0 24px 70px rgba(0, 0, 0, 0.55),
    inset 0 0 0 1px rgba(255, 255, 255, 0.09);
}
.disc img { width: 100%; height: 100%; object-fit: cover; }
.disc--spin { animation: spin 22s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.disc__ph { color: rgba(255, 255, 255, 0.28); }
/* 唱片中心的小孔 */
.disc__hole {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 13%;
  height: 13%;
  border-radius: 50%;
  transform: translate(-50%, -50%);
  background: #17181a;
  box-shadow: inset 0 0 0 6px rgba(255, 255, 255, 0.08);
}

.title {
  margin: 26px 0 0;
  font-size: 22px;
  font-weight: 600;
  color: #fff;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.artist {
  margin: 8px 0 0;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.56);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tags { display: flex; align-items: center; gap: 8px; margin-top: 14px; }
.tag-lossless {
  font-size: 10px;
  font-style: italic;
  font-weight: 700;
  letter-spacing: 0.02em;
  padding: 2px 5px;
  border-radius: 2px;
  color: #17181a;
  background: #ffb347;
}
.tag-plain {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  color: rgba(255, 255, 255, 0.6);
  background: rgba(255, 255, 255, 0.1);
}

.fav {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 16px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.2);
  background: transparent;
  color: rgba(255, 255, 255, 0.72);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.16s var(--ease);
}
.actions { display: flex; align-items: center; gap: 10px; margin-top: 18px; }
.fav:hover { border-color: var(--brand); color: var(--brand); }
.fav--on { border-color: var(--brand); color: var(--brand); background: rgba(49, 194, 124, 0.12); }

/* ---- 右：歌词 ---- */
.right {
  height: 100%;
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-width: 0;
  overflow: hidden;
}

.lines {
  max-height: 74vh;
  overflow-y: auto;
  padding: 12vh 0;
  scrollbar-width: none;
  mask-image: linear-gradient(180deg, transparent, #000 14%, #000 86%, transparent);
}
.lines::-webkit-scrollbar { display: none; }

.line {
  margin: 0 0 6px;
  padding: calc(7px * var(--lyric-scale, 1)) 0;
  /* 字号跟随「设置 → 歌词字号」 */
  font-size: calc(17px * var(--lyric-scale, 1));
  line-height: 1.6;
  color: rgba(255, 255, 255, 0.6);
  cursor: pointer;
  transition: color 0.3s var(--ease), transform 0.3s var(--ease);
  transform-origin: left center;
}
.line:hover { color: rgba(255, 255, 255, 0.85); }
.line--past { color: rgba(255, 255, 255, 0.34); }
.line--now {
  color: var(--brand);
  font-size: calc(21px * var(--lyric-scale, 1));
  font-weight: 600;
  transform: scale(1.01);
  text-shadow: 0 0 26px rgba(49, 194, 124, 0.35);
}

.state {
  flex: 1;
  display: grid;
  place-items: center;
  align-content: center;
  gap: 10px;
  color: rgba(255, 255, 255, 0.4);
  font-size: 14px;
}
.state p { margin: 0; }

/* ---- 底部：进度与控制 ---- */
.bar {
  position: relative;
  z-index: 2;
  display: grid;
  grid-template-columns: 52px 1fr 52px;
  align-items: center;
  gap: 14px;
  padding: 6px 8vw 0;
  color: rgba(255, 255, 255, 0.5);
}
.bar__time {
  font-family: var(--font-num);
  font-size: 12px;
  text-align: center;
}
.bar :deep(.bar__track) { background: rgba(255, 255, 255, 0.16); }

.bar__controls {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 26px;
  padding: 10px 0 22px;
}
.ctl {
  width: 44px;
  height: 44px;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: rgba(255, 255, 255, 0.72);
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: color 0.16s var(--ease), background 0.16s var(--ease);
}
.ctl:hover { color: #fff; background: rgba(255, 255, 255, 0.1); }
.ctl--main {
  width: 58px;
  height: 58px;
  background: var(--brand);
  color: var(--on-brand);
  box-shadow: 0 8px 26px rgba(49, 194, 124, 0.4);
}
.ctl--main:hover { background: var(--brand-hover); color: #fff; }

/* 进入/退出动画 */
.page-enter-active,
.page-leave-active { transition: opacity 0.28s var(--ease); }
.page-enter-from,
.page-leave-to { opacity: 0; }
.page-enter-active .stage,
.page-enter-active .bar { transition: transform 0.34s var(--ease); }
.page-enter-from .stage,
.page-enter-from .bar { transform: translateY(16px); }

@media (max-width: 900px) {
  .stage { grid-template-columns: 1fr; gap: 20px; padding: 24px 6vw 0; }
  .left { flex-direction: row; gap: 16px; text-align: left; flex-wrap: wrap; }
  .disc { width: 110px; height: 110px; }
  .title { margin-top: 0; font-size: 18px; }
  .lines { max-height: 40vh; }
}
</style>
