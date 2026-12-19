<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { coverUrl } from '../api'
import type { Track } from '../api'
import { usePlayer } from '../composables/usePlayer'
import { useResolve } from '../composables/useResolve'

const props = defineProps<{
  title: string
  tracks: Track[]
  /** 匹配进度文案，空表示没在匹配 */
  progress?: string
  matching?: boolean
  kind?: 'playlist' | 'favorite' | 'local' | 'public'
  /** 只有平台歌单才需要「重新匹配」，本地歌单/收藏里都是已可播的曲目 */
  allowRematch?: boolean
}>()

const emit = defineEmits<{
  rematch: []
  remove: []
}>()

const confirming = ref(false)

const player = usePlayer()
const resolve = useResolve()

const cover = computed(() => props.tracks.find((t) => t.cover)?.cover || '')
const playable = computed(() => props.tracks.filter((t) => t.url && !t.unresolved))
const lossless = computed(() => props.tracks.filter((t) => t.lossless).length)
const hiRes = computed(() => props.tracks.filter((t) => t.hi_res).length)
/** 公开歌单带回来的是待匹配条目（没有直链），但点播放会自动去配，所以不能按「可播数」禁用 */
const isPublic = computed(() => props.kind === 'public')
const canPlay = computed(() => playable.value.length > 0 || (isPublic.value && props.tracks.length > 0))

function playAll() {
  // 公开歌单：先放第一首，播放器会顺手插队匹配
  if (isPublic.value && !playable.value.length) {
    const first = props.tracks[0]
    if (first) void resolve.play(first, props.tracks)
    return
  }
  // 优先从已匹配的那首开始；一首都没匹配好就从头开始，播放器会边走边等
  const first = playable.value[0] || props.tracks[0]
  if (first) player.playTrack(first, props.tracks)
}

/** 从随机一首开始，符合"随机播放全部"的直觉 */
function shuffleAll() {
  if (isPublic.value && !playable.value.length) {
    const pool = props.tracks
    if (!pool.length) return
    player.setMode('shuffle')
    void resolve.play(pool[Math.floor(Math.random() * pool.length)], pool)
    return
  }
  const list = playable.value
  if (!list.length) return
  player.setMode('shuffle')
  player.playTrack(list[Math.floor(Math.random() * list.length)], props.tracks)
}
</script>

<template>
  <header class="detail">
    <div class="detail__cover" :class="{ 'detail__cover--fav': kind === 'favorite' }">
      <img v-if="cover" :src="coverUrl(cover)" alt="" />
      <AppIcon v-else :name="kind === 'favorite' ? 'heart-fill' : 'disc'" :size="46" />
    </div>

    <div class="detail__main">
      <div class="detail__kind">
        {{ kind === 'favorite' ? '我的收藏' : kind === 'local' ? '本地歌单' : isPublic ? '发现歌单' : '歌单' }}
      </div>
      <h1 class="detail__title">{{ title }}</h1>

      <p class="detail__stats">
        <span>{{ tracks.length }} 首</span>
        <template v-if="isPublic">
          <span class="dot">·</span>
          <span class="detail__sq">点播放自动去匹配音源</span>
        </template>
        <template v-else>
          <span class="dot">·</span>
          <span>可播 {{ playable.length }}</span>
          <span class="dot">·</span>
          <span class="detail__sq">无损 {{ lossless }}<template v-if="hiRes"> · Hi-Res {{ hiRes }}</template></span>
        </template>
      </p>

      <!-- 匹配结束后也要留着：它会告诉用户「滚动到底还会自动匹配更多」 -->
      <p v-if="progress" class="detail__progress" :class="{ 'detail__progress--idle': !matching }">
        {{ progress }}
      </p>

      <div class="detail__actions">
        <button class="btn btn--primary" :disabled="!canPlay" @click="playAll">
          <AppIcon name="play" :size="15" />播放全部
        </button>
        <button class="btn" :disabled="!canPlay" @click="shuffleAll">
          <AppIcon name="shuffle" :size="15" />随机播放
        </button>
        <button v-if="allowRematch" class="btn" :disabled="matching" @click="emit('rematch')">
          <AppIcon name="refresh" :size="14" />{{ matching ? '匹配中…' : '重新匹配' }}
        </button>

        <!-- 本地歌单可以删掉；点一次变「确认删除」，避免误触 -->
        <button
          v-if="kind === 'local'"
          class="btn"
          :class="{ 'btn--danger': confirming }"
          @click="confirming ? emit('remove') : (confirming = true)"
        >
          <AppIcon name="trash" :size="14" />{{ confirming ? '确认删除' : '删除歌单' }}
        </button>
      </div>
    </div>

    <div v-if="matching" class="detail__bar"><span></span></div>
  </header>
</template>

<style scoped>
.detail {
  position: relative;
  display: flex;
  gap: 22px;
  padding: 4px 0 22px;
  margin-bottom: 8px;
  border-bottom: 1px solid var(--line-soft);
}

.detail__cover {
  width: 148px;
  height: 148px;
  flex: none;
  border-radius: var(--radius);
  overflow: hidden;
  background: var(--bg-hover);
  display: grid;
  place-items: center;
  color: var(--text-5);
  box-shadow: var(--shadow);
  border: 1px solid var(--line);
}
.detail__cover img { width: 100%; height: 100%; object-fit: cover; }
.detail__cover--fav { background: var(--brand-soft); color: var(--brand); }

.detail__main { display: flex; flex-direction: column; justify-content: center; min-width: 0; }
.detail__kind { font-size: 11px; color: var(--text-4); letter-spacing: 0.1em; }
.detail__title {
  margin: 6px 0 0;
  font-size: 24px;
  font-weight: 600;
  color: var(--text-1);
  letter-spacing: -0.01em;
}
.detail__stats { margin: 10px 0 0; font-size: 12px; color: var(--text-4); display: flex; align-items: center; gap: 8px; }
.dot { color: var(--text-5); }
.detail__sq { color: var(--flac); }
.detail__progress { margin: 6px 0 0; font-size: 12px; color: var(--brand); }
.detail__progress--idle { color: var(--text-4); }

.detail__actions { display: flex; align-items: center; gap: 10px; margin-top: 16px; }
.btn--danger { border-color: var(--danger); color: var(--danger); background: #fdecec; }

.detail__bar {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 6px;
  height: 2px;
  border-radius: 2px;
  background: var(--line);
  overflow: hidden;
}
.detail__bar span {
  display: block;
  width: 36%;
  height: 100%;
  background: var(--brand);
  animation: slide 1.4s ease-in-out infinite;
}
@keyframes slide {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(340%); }
}

/* 手机上封面缩小、文字换行，按钮排成两等分一行，别顶出屏幕 */
@media (max-width: 768px) {
  .detail {
    flex-direction: row;
    gap: 12px;
    padding-bottom: 16px;
  }
  .detail__cover { width: 92px; height: 92px; }
  .detail__title { font-size: 19px; }
  .detail__stats { font-size: 11px; gap: 6px; flex-wrap: wrap; }
  .detail__progress { font-size: 11px; }
  .detail__actions {
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 12px;
  }
  .detail__actions .btn {
    flex: 1 1 calc(50% - 4px);
    justify-content: center;
    height: 34px;
  }
}
</style>
