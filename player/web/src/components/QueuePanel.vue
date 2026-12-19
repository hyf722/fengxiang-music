<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { usePlayer } from '../composables/usePlayer'
import { coverUrl } from '../api'
import type { Track } from '../api'
import { fmtDuration } from '../utils/format'

const show = defineModel<boolean>({ default: false })
const player = usePlayer()
const tab = ref<'queue' | 'history'>('queue')

const list = computed(() => (tab.value === 'queue' ? player.playableQueue.value : player.history.value))
const currentId = computed(() => player.current.value?.id)

function clear() {
  const n = tab.value === 'queue' ? player.queue.value.length : player.history.value.length
  if (!n) return
  const what = tab.value === 'queue' ? '播放队列' : '最近播放记录'
  // 队列现在会持久化，清掉就找不回来了，值得问一句
  if (!window.confirm(`清空${what}（${n} 首）？`)) return
  if (tab.value === 'queue') player.clearQueue()
  else player.clearHistory()
}

/* 拖拽排序：只有「播放队列」和「最近播放」两个 tab，前者才有意义 */
const draggingId = ref('')
const overId = ref('')

function onDragStart(track: Track, e: DragEvent) {
  if (tab.value !== 'queue') {
    e.preventDefault()
    return
  }
  draggingId.value = track.id
  if (e.dataTransfer) {
    e.dataTransfer.effectAllowed = 'move'
    // 不 setData 的话部分浏览器不会触发 drop
    e.dataTransfer.setData('text/plain', track.id)
  }
}

function onDragOver(track: Track, e: DragEvent) {
  if (!draggingId.value || tab.value !== 'queue') return
  e.preventDefault()
  if (e.dataTransfer) e.dataTransfer.dropEffect = 'move'
  overId.value = track.id
}

function onDrop(track: Track, e: DragEvent) {
  e.preventDefault()
  const from = draggingId.value
  resetDrag()
  if (!from || from === track.id) return
  player.moveInQueue(from, track.id)
}

function resetDrag() {
  draggingId.value = ''
  overId.value = ''
}
</script>

<template>
  <Transition name="panel">
    <aside v-if="show" class="queue">
      <div class="queue__head">
        <div class="queue__tabs">
          <button class="queue__tab" :class="{ 'queue__tab--on': tab === 'queue' }" @click="tab = 'queue'">
            播放队列 {{ player.playableQueue.value.length }}
          </button>
          <button class="queue__tab" :class="{ 'queue__tab--on': tab === 'history' }" @click="tab = 'history'">
            最近播放
          </button>
        </div>
        <div class="queue__tools">
          <button
            v-if="list.length"
            class="queue__clear"
            :title="tab === 'queue' ? '清空队列' : '清空记录'"
            @click="clear"
          >
            <AppIcon name="trash" :size="14" />
          </button>
          <button class="icon-btn" @click="show = false"><AppIcon name="close" :size="15" /></button>
        </div>
      </div>

      <ul v-if="list.length" class="queue__list">
        <li
          v-for="(t, i) in list"
          :key="t.id"
          class="item"
          :class="{
            'item--now': t.id === currentId,
            'item--dragging': draggingId === t.id,
            'item--over': overId === t.id && draggingId !== t.id,
          }"
          :draggable="tab === 'queue'"
          @click="player.playTrack(t)"
          @dragstart="onDragStart(t, $event)"
          @dragover="onDragOver(t, $event)"
          @dragleave="overId = ''"
          @drop="onDrop(t, $event)"
          @dragend="resetDrag"
        >
          <span class="item__idx">
            <span v-if="t.id === currentId && player.playing.value" class="eq"><i></i><i></i><i></i></span>
            <template v-else>{{ i + 1 }}</template>
          </span>
          <img v-if="t.cover" class="item__cover" :src="coverUrl(t.cover)" alt="" loading="lazy" />
          <span v-else class="item__cover item__cover--ph"><AppIcon name="disc" :size="14" /></span>
          <span class="item__text">
            <span class="item__title ellipsis">{{ t.title }}</span>
            <span class="item__sub ellipsis">{{ t.artists }}</span>
          </span>
          <span v-if="t.hi_res" class="tag-hires" :title="t.quality_label">Hi-Res</span>
          <span v-else-if="t.lossless_verified" class="tag-flac" :title="t.quality_label">SQ</span>
          <span v-else-if="t.lossless" class="tag-flac tag-unverified" title="尚未通过文件头校验">SQ?</span>
          <span class="item__dur">{{ fmtDuration(t.duration) }}</span>
          <button
            v-if="tab === 'queue'"
            class="item__del"
            title="从队列移除"
            @click.stop="player.removeFromQueue(t)"
          >
            <AppIcon name="close" :size="12" />
          </button>
        </li>
      </ul>
      <p v-else class="empty">
        {{ tab === 'queue' ? '队列是空的，去搜一首歌' : '还没播过歌' }}
      </p>
    </aside>
  </Transition>
</template>

<style scoped>
.queue {
  position: fixed;
  /* 和主体那一列（最宽 1480）的右边缘对齐，宽屏上不会飘到屏幕最右 */
  right: max(0px, calc((100vw - 1480px) / 2));
  top: 58px;
  bottom: var(--player-h);
  width: 360px;
  background: var(--bg-panel);
  border-left: 1px solid var(--line);
  z-index: 690;
  display: flex;
  flex-direction: column;
}
.queue__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 10px 12px 14px;
  border-bottom: 1px solid var(--line-soft);
}
.queue__tabs { display: flex; gap: 4px; }
.queue__tab {
  height: 26px;
  padding: 0 12px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--text-4);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.16s var(--ease);
}
.queue__tab--on { background: var(--brand-soft); color: var(--brand); }
.queue__tools { display: flex; align-items: center; gap: 2px; }
.queue__clear {
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--text-4);
  display: grid;
  place-items: center;
  cursor: pointer;
}
.queue__clear:hover { background: #fdecec; color: var(--danger); }

.queue__list { list-style: none; margin: 0; padding: 8px; overflow-y: auto; flex: 1; min-height: 0; }
.item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 7px 9px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  min-width: 0;
  transition: background 0.14s var(--ease);
}
.item:hover { background: var(--bg-hover); }
.item--now { background: var(--brand-soft); }
.item--now .item__title { color: var(--brand); }

/* 拖拽排序的视觉反馈 */
.item--dragging { opacity: 0.4; }
.item--over { box-shadow: inset 0 2px 0 var(--brand); }
.item__idx {
  width: 18px;
  flex: none;
  text-align: center;
  font-family: var(--font-num);
  font-size: 11px;
  color: var(--text-5);
}
.item__cover { width: 36px; height: 36px; border-radius: var(--radius-sm); object-fit: cover; flex: none; border: 1px solid var(--line); }
.item__cover--ph { display: grid; place-items: center; background: var(--bg-hover); color: var(--text-5); }
.item__text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.item__title { font-size: 13px; color: var(--text-1); }
.item__sub { font-size: 11px; color: var(--text-4); }
.item__dur { font-family: var(--font-num); font-size: 11px; color: var(--text-5); flex: none; }
.item__del {
  width: 20px;
  height: 20px;
  flex: none;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--text-5);
  display: grid;
  place-items: center;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.14s var(--ease), color 0.14s var(--ease);
}
.item:hover .item__del { opacity: 1; }
.item__del:hover { color: var(--danger); background: #fdecec; }

.eq { display: inline-flex; align-items: flex-end; gap: 2px; height: 11px; }
.eq i { display: block; width: 2px; background: var(--brand); animation: eq 0.9s ease-in-out infinite; }
.eq i:nth-child(1) { height: 40%; }
.eq i:nth-child(2) { height: 100%; animation-delay: 0.2s; }
.eq i:nth-child(3) { height: 60%; animation-delay: 0.4s; }
@keyframes eq {
  0%, 100% { transform: scaleY(0.4); }
  50% { transform: scaleY(1); }
}

.empty { flex: 1; display: grid; place-items: center; margin: 0; color: var(--text-4); font-size: 13px; }

.panel-enter-active,
.panel-leave-active { transition: transform 0.26s var(--ease); }
.panel-enter-from,
.panel-leave-to { transform: translateX(100%); }

/* 手机上队列改成整屏浮层，从右侧滑入 */
@media (max-width: 768px) {
  .queue {
    left: 0;
    right: 0;
    top: 0;
    width: auto;
    bottom: 0;
    z-index: 900;
    border-left: 0;
  }
  .queue__head { padding-top: max(14px, env(safe-area-inset-top, 0px)); }
  .item { padding: 12px 14px; }
  .item__title { font-size: 13px; }
}
</style>
