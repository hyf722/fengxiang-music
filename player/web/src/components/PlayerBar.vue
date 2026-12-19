<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import ProgressBar from './ProgressBar.vue'
import { usePlayer, MODE_LABEL } from '../composables/usePlayer'
import type { PlayMode } from '../composables/usePlayer'
import { useFavorites } from '../composables/useFavorites'
import { useVersions } from '../composables/useVersions'
import { useToast } from '../composables/useToast'
import { useSwipe } from '../composables/useSwipe'
import { api, coverUrl } from '../api'
import type { Track } from '../api'
import { fmtTime } from '../utils/format'

const MODE_ICON: Record<PlayMode, 'repeat' | 'repeat-one' | 'shuffle'> = {
  order: 'repeat',
  single: 'repeat-one',
  shuffle: 'shuffle',
}

const player = usePlayer()
const { isFav, toggle } = useFavorites()
const versions = useVersions()
const toast = useToast()
const showLyric = defineModel<boolean>('showLyric', { default: false })
const showQueue = defineModel<boolean>('showQueue', { default: false })

/**
 * 播放条手势（对齐 QQ 音乐 MiniPlayer）。
 *
 *  - 左右横滑：切歌（QQ 音乐 V5 的标志性操作，不用进播放页就能换歌）
 *  - 上滑：展开成全屏播放页
 */
const narrow = ref(typeof window !== 'undefined' ? window.innerWidth <= 768 : false)
const { handlers: barSwipeHandlers } = useSwipe(
  (dir) => {
    if (dir === 'left') player.playNext()
    else if (dir === 'right') player.playPrev()
    else if (dir === 'up' && player.current.value) showLyric.value = true
  },
  { minDistance: 40, dominance: 1.2 },
)

const hasTrack = computed(() => Boolean(player.current.value))
const active = computed(() => isFav(player.current.value))

async function downloadCurrent() {
  const track = player.current.value as Track | null
  if (!track) return
  try {
    const { job } = await api.download(track)
    const milestones = new Set<number>()
    const timer = window.setInterval(async () => {
      const s = await api.downloadStatus(job)
      if (s.state === 'running') {
        const pct = s.total ? Math.round((s.done / s.total) * 100) : 0
        const mark = Math.floor(pct / 25) * 25
        if (mark && !milestones.has(mark)) {
          milestones.add(mark)
          toast.push(`下载中 ${mark}%（${(s.done / 1048576).toFixed(0)} MB）`)
        }
        return
      }
      window.clearInterval(timer)
      if (s.state === 'done') toast.push(`已保存：${(s.file || '').split(/[\\/]/).pop()}`)
      else toast.push(`下载失败：${s.error || ''}`, true)
    }, 800)
  } catch (err) {
    toast.push(`下载失败：${(err as Error).message}`, true)
  }
}
</script>

<template>
  <div class="player" v-on="narrow ? barSwipeHandlers : {}">
    <!-- 左：封面 + 曲目信息 + 喜欢 -->
    <div class="now">
      <div class="now__cover" @click="showLyric = !showLyric">
        <img v-if="player.current.value?.cover" :src="coverUrl(player.current.value.cover)" alt="" />
        <AppIcon v-else name="disc" :size="22" />
        <span class="now__mask"><AppIcon name="disc" :size="16" /></span>
      </div>
      <div class="now__meta">
        <div class="now__title ellipsis">
          {{ player.current.value?.title || '未在播放' }}
        </div>
        <div class="now__sub ellipsis">
          {{ player.current.value?.artists || '选一首歌开始' }}
          <span v-if="player.current.value?.hi_res" class="now__sq" :title="player.current.value?.quality_label">Hi-Res</span>
          <span v-else-if="player.current.value?.lossless_verified" class="now__sq" :title="player.current.value?.quality_label">SQ</span>
          <span v-else-if="player.current.value?.lossless" class="now__sq" title="尚未通过文件头校验">SQ?</span>
        </div>
      </div>
      <button
        v-if="hasTrack"
        class="icon-btn"
        :class="{ 'is-on': active }"
        :title="active ? '取消喜欢' : '喜欢'"
        @click="toggle(player.current.value as Track)"
      >
        <AppIcon :name="active ? 'heart-fill' : 'heart'" :size="16" />
      </button>

      <!-- 有别的版本时才出现，点开换版本 -->
      <button
        v-if="hasTrack && versions.hasAlternatives(player.current.value)"
        class="version-btn"
        title="切换这首歌的其他版本"
        @click="versions.showVersionPicker(player.current.value as Track)"
      >
        版本
      </button>
    </div>

    <!-- 中：控制 + 进度 -->
    <div class="center">
      <div class="controls">
        <button class="icon-btn ctrl-prev" title="上一首" @click="player.playPrev()">
          <AppIcon name="prev" :size="18" />
        </button>
        <button
          class="play"
          :disabled="!hasTrack"
          :title="player.playing.value ? '暂停（空格）' : '播放（空格）'"
          :aria-label="player.playing.value ? '暂停' : '播放'"
          @click="player.toggle()"
        >
          <AppIcon :name="player.playing.value ? 'pause' : 'play'" :size="19" />
        </button>
        <button class="icon-btn" title="下一首" @click="player.playNext()">
          <AppIcon name="next" :size="18" />
        </button>
        <!-- 手机上右侧那排按钮被隐藏了，队列入口挪到这里 -->
        <button
          class="icon-btn ctrl-queue"
          title="播放队列"
          :class="{ 'is-on': showQueue }"
          @click="showQueue = !showQueue"
        >
          <AppIcon name="list" :size="17" />
        </button>
      </div>
      <div class="timeline">
        <span class="time">{{ fmtTime(player.time.value) }}</span>
        <ProgressBar :value="player.progress.value" :disabled="!hasTrack" @seek="player.seek($event)" />
        <span class="time">{{ fmtTime(player.duration.value) }}</span>
      </div>
    </div>

    <!-- 右：下载 / 音量 / 播放模式 / 歌词 / 队列 -->
    <div class="right">
      <button class="icon-btn" title="下载" :disabled="!hasTrack" @click="downloadCurrent">
        <AppIcon name="download" :size="17" />
      </button>
      <div class="volume">
        <button class="icon-btn icon-btn--sm" :title="player.muted.value ? '取消静音' : '静音'" @click="player.toggleMute()">
          <AppIcon :name="player.muted.value ? 'volume-mute' : 'volume'" :size="15" />
        </button>
        <input
          class="volume__range"
          type="range"
          min="0"
          max="100"
          :value="Math.round(player.volume.value * 100)"
          @input="player.setVolume(Number(($event.target as HTMLInputElement).value) / 100)"
        />
      </div>
      <button
        class="icon-btn"
        :class="{ 'is-on': player.mode.value !== 'order' }"
        :title="MODE_LABEL[player.mode.value]"
        @click="player.cycleMode()"
      >
        <AppIcon :name="MODE_ICON[player.mode.value]" :size="17" />
      </button>
      <button class="icon-btn" :class="{ 'is-on': showLyric }" title="歌词" @click="showLyric = !showLyric">
        <AppIcon name="disc" :size="17" />
      </button>
      <button class="icon-btn" :class="{ 'is-on': showQueue }" title="播放队列" @click="showQueue = !showQueue">
        <AppIcon name="list" :size="17" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.player {
  position: fixed;
  left: 50%;
  transform: translateX(-50%);
  bottom: 0;
  width: 100%;
  max-width: 1480px;
  height: var(--player-h);
  display: grid;
  grid-template-columns: minmax(220px, 1fr) minmax(340px, 1.5fr) minmax(200px, 1fr);
  align-items: center;
  gap: 24px;
  padding: 0 22px;
  background: var(--bg-player);
  border-top: 1px solid var(--line);
  z-index: 800;
}

.now { display: flex; align-items: center; gap: 12px; min-width: 0; }
.now__cover {
  position: relative;
  width: 50px;
  height: 50px;
  border-radius: var(--radius);
  overflow: hidden;
  background: var(--bg-hover);
  display: grid;
  place-items: center;
  color: var(--text-5);
  cursor: pointer;
  flex: none;
  border: 1px solid var(--line);
}
.now__cover img { width: 100%; height: 100%; object-fit: cover; }
.now__mask {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  color: #fff;
  display: grid;
  place-items: center;
  opacity: 0;
  transition: opacity 0.18s var(--ease);
}
.now__cover:hover .now__mask { opacity: 1; }
.now__meta { min-width: 0; }
.now__title { font-size: 14px; color: var(--text-1); }
.now__sub { font-size: 12px; color: var(--text-4); margin-top: 3px; display: flex; align-items: center; gap: 6px; }
.now__sq {
  font-size: 9px;
  font-style: italic;
  font-weight: 700;
  border: 1px solid var(--flac);
  border-radius: 2px;
  color: var(--flac);
  padding: 0 3px;
  line-height: 13px;
}

/* 版本切换：胶囊样式，和 QQ 音乐的「版本」按钮一个意思 */
.version-btn {
  flex: none;
  height: 22px;
  padding: 0 9px;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  background: var(--bg-panel);
  color: var(--text-3);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.16s var(--ease);
}
.version-btn:hover { border-color: var(--brand); color: var(--brand); background: var(--brand-soft); }

.center { display: flex; flex-direction: column; align-items: center; gap: 7px; }
.controls { display: flex; align-items: center; gap: 16px; }
.play {
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: 50%;
  background: var(--brand);
  color: var(--on-brand);
  display: grid;
  place-items: center;
  cursor: pointer;
  transition: background 0.18s var(--ease), transform 0.12s var(--ease);
  box-shadow: 0 2px 14px rgba(255, 92, 114, 0.38);
}
.play:hover { background: var(--brand-hover); }
.play:active { transform: scale(0.94); }
.play:disabled { background: var(--bg-active); color: var(--text-5); box-shadow: none; cursor: default; }

.timeline { display: flex; align-items: center; gap: 10px; width: 100%; }
.time {
  font-family: var(--font-num);
  font-size: 11px;
  color: var(--text-4);
  min-width: 34px;
  text-align: center;
}

.right { display: flex; align-items: center; justify-content: flex-end; gap: 6px; }
/* 队列按钮默认隐藏：桌面端右侧已经有了，移动端才挪到控制区里 */
.ctrl-queue { display: none; }
.volume { display: flex; align-items: center; gap: 4px; color: var(--text-4); }
.icon-btn--sm { width: 28px; height: 28px; }
.volume__range {
  -webkit-appearance: none;
  appearance: none;
  width: 70px;
  height: 3px;
  border-radius: 3px;
  background: #e4e4e4;
  outline: none;
}
.volume__range::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  background: var(--brand);
  cursor: pointer;
}

@media (max-width: 980px) {
  .player { grid-template-columns: 1fr auto; gap: 12px; height: 100px; padding: 8px 14px; }
  .center { grid-column: 1 / -1; order: 3; }
}

/* ---------------------------------------------------------------- 移动端
   桌面那套「左信息 / 中控制 / 右音量」在手机上放不下，
   压成一条迷你播放条：封面 + 歌名 + 上一首/播放/下一首，点封面展开整屏播放页。 */
@media (max-width: 768px) {
  .player {
    height: calc(var(--mobile-player-h) + env(safe-area-inset-bottom, 0px));
    padding: 0 8px env(safe-area-inset-bottom, 0px);
    bottom: var(--tabbar-h);
    max-width: none;
    gap: 6px;
    grid-template-columns: 1fr auto;
    z-index: 790;
  }

  /* 移动端不要进度条那一行，也不要右侧的音量/模式/队列区 */
  .timeline { display: none; }
  .center { grid-column: auto; order: 0; }
  .right { display: none; }
  /* 队列入口在移动端移到控制区，上一首让位 */
  .ctrl-queue { display: grid; }
  .ctrl-prev { display: none; }

  .now { gap: 10px; }
  .now__cover { width: 42px; height: 42px; border-radius: 8px; }
  .now__title { font-size: 13px; }
  .now__sub { font-size: 10px; }
  /* 收藏和「版本」在整屏播放页里有，迷你条上放不下 */
  .now :deep(.icon-btn), .version-btn { display: none; }

  .controls { gap: 2px; }
  .player :deep(.icon-btn) { width: 38px; height: 38px; }
  .player :deep(.play) { width: 44px; height: 44px; }
}
</style>
