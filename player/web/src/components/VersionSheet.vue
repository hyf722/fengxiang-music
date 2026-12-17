<script setup lang="ts">
import { computed, onUnmounted, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { useVersions } from '../composables/useVersions'
import { usePlayer } from '../composables/usePlayer'
import { coverUrl } from '../api'
import type { Track } from '../api'
import { fmtDuration } from '../utils/format'
import { baseTitle } from '../utils/versions'

const versions = useVersions()
const player = usePlayer()

const list = computed(() => versions.targetVersions.value)
const currentId = computed(() => player.current.value?.id)
/** 用基准曲名做标题，避免「晴天 (Live)」这种长串 */
const heading = computed(() => (versions.target.value ? baseTitle(versions.target.value.title) : ''))

function pick(track: Track) {
  player.playTrack(track)
  versions.closePicker()
}

/** Esc 关闭：弹窗一律支持，和「添加到歌单」保持一致 */
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && versions.open.value) versions.closePicker()
}
watch(() => versions.open.value, (on) => {
  if (on) window.addEventListener('keydown', onKey)
  else window.removeEventListener('keydown', onKey)
})
onUnmounted(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <Teleport to="body">
    <Transition name="sheet">
      <div v-if="versions.open.value" class="mask" @click.self="versions.closePicker()">
        <div class="sheet">
          <header class="sheet__head">
            <div class="sheet__title">
              <span class="sheet__name">{{ heading }}</span>
              <span class="sheet__count">{{ list.length }} 个版本</span>
            </div>
            <button class="icon-btn" @click="versions.closePicker()">
              <AppIcon name="close" :size="16" />
            </button>
          </header>

          <ul class="list">
            <li
              v-for="v in list"
              :key="v.track.id"
              class="row"
              :class="{ 'row--now': v.track.id === currentId }"
              @click="pick(v.track)"
            >
              <span class="row__main">
                <span class="row__label">
                  {{ v.label }}
                  <span v-if="v.track.id === currentId" class="row__tag">播放中</span>
                </span>
                <span class="row__meta">
                  {{ v.track.artists || '未知歌手' }}
                  <em v-if="v.track.album"> · {{ v.track.album }}</em>
                  <!-- 同名版本很多，把音源和时长也带上才好区分 -->
                  <em> · {{ fmtDuration(v.track.duration) }}</em>
                </span>
              </span>

              <span class="row__badges">
                <span v-if="v.track.lossless" class="tag-flac">SQ</span>
                <span class="tag-src">{{ v.track.matched_by || v.track.source_label }}</span>
              </span>

              <button v-if="v.track.id !== currentId" class="row__play">
                <AppIcon name="play" :size="12" />
              </button>
              <img
                v-else
                class="row__cover"
                :src="coverUrl(v.track.cover)"
                alt=""
                v-show="v.track.cover"
              />
            </li>
          </ul>

          <p v-if="!list.length" class="empty">没有找到同一首歌的其他版本</p>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  z-index: 965;
  background: rgba(0, 0, 0, 0.42);
  display: grid;
  place-items: center;
}
.sheet {
  width: 480px;
  max-height: 70vh;
  display: flex;
  flex-direction: column;
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-lg);
  overflow: hidden;
}

.sheet__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 14px 14px 20px;
  border-bottom: 1px solid var(--line-soft);
}
.sheet__title { display: flex; align-items: baseline; gap: 9px; min-width: 0; }
.sheet__name {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.sheet__count { font-size: 11px; color: var(--text-4); flex: none; }

.list { list-style: none; margin: 0; padding: 8px; overflow-y: auto; }
.row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: background 0.14s var(--ease);
}
.row:hover { background: var(--bg-hover); }
.row--now { background: var(--brand-soft); }
.row--now .row__label { color: var(--brand); }

.row__main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.row__label { display: flex; align-items: center; gap: 7px; font-size: 14px; color: var(--text-1); }
.row__tag {
  font-size: 10px;
  padding: 1px 5px;
  border-radius: 3px;
  background: var(--brand);
  color: var(--on-brand);
}
.row__meta { font-size: 12px; color: var(--text-4); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.row__meta em { font-style: normal; opacity: 0.72; }

.row__badges { display: flex; align-items: center; gap: 6px; flex: none; }
.row__play {
  width: 24px;
  height: 24px;
  flex: none;
  border: 1px solid var(--brand);
  border-radius: 50%;
  background: transparent;
  color: var(--brand);
  display: grid;
  place-items: center;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.14s var(--ease);
}
.row:hover .row__play { opacity: 1; }
.row__cover { width: 24px; height: 24px; border-radius: 3px; object-fit: cover; flex: none; }

.empty { margin: 0; padding: 28px 0; text-align: center; color: var(--text-4); font-size: 13px; }

.sheet-enter-active,
.sheet-leave-active { transition: opacity 0.18s var(--ease); }
.sheet-enter-active .sheet,
.sheet-leave-active .sheet { transition: transform 0.22s var(--ease); }
.sheet-enter-from,
.sheet-leave-to { opacity: 0; }
.sheet-enter-from .sheet,
.sheet-leave-to .sheet { transform: translateY(10px) scale(0.98); }
</style>
