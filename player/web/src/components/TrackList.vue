<script setup lang="ts">
import { computed, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { usePlayer } from '../composables/usePlayer'
import { useFavorites } from '../composables/useFavorites'
import { useVersions } from '../composables/useVersions'
import { useResolve } from '../composables/useResolve'
import { useToast } from '../composables/useToast'
import { useSelection } from '../composables/useSelection'
import { useLongPress, syntheticMouse } from '../composables/useLongPress'
import { coverUrl } from '../api'
import type { Track } from '../api'
import { fmtDuration } from '../utils/format'

const props = defineProps<{
  tracks: Track[]
  /** 歌单/收藏页已有详情头部（含播放全部），列表就不再重复一遍工具条 */
  hideBar?: boolean
  /** 这个列表能不能批量移除（本地歌单/收藏可以，搜索结果不行） */
  removable?: boolean
}>()

const player = usePlayer()
const { toggle, isFav } = useFavorites()
const versions = useVersions()
const resolve = useResolve()

const list = computed(() => props.tracks.filter((t) => t.title))
const playable = computed(() => list.value.filter((t) => t.url && !t.unresolved))
const currentId = computed(() => player.current.value?.id)

/** 点一首：已匹配的直接播，未匹配的先插队匹配再播 */
function playOne(track: Track) {
  resolve.play(track, list.value, (fresh) => {
    emit('resolved', track.id, fresh)
  })
}

function playAll() {
  const first = list.value.find((t) => resolve.playable(t)) || list.value[0]
  if (first) playOne(first)
}

/** 右键菜单由 App 统一渲染，这里只上报坐标与曲目 */
const emit = defineEmits<{
  contextMenu: [ev: MouseEvent, track: Track]
  /** 某首刚匹配好，App 用它回填列表 */
  resolved: [trackId: string, fresh: Track]
  /** 批量加入歌单 */
  addMany: [tracks: Track[]]
  /** 批量移除（由父组件决定从哪个列表里删） */
  removeMany: [ids: string[]]
}>()

// 列表内容变化时清空选择由 useSelection 内部处理

/** 键盘上下选中的行，QQ音乐里也是靠方向键在列表里走 */
const focusIndex = ref(-1)
function onKey(e: KeyboardEvent) {
  if (e.code === 'Enter' && focusIndex.value >= 0) {
    e.preventDefault()
    const t = list.value[focusIndex.value]
    if (t) playOne(t)
    return
  }
  if (e.code === 'Escape' && selected.value.size) {
    // 有弹层开着时 Esc 归弹层用，别顺手把多选也清了
    if (document.querySelector('.mask')) return
    e.preventDefault()
    clearSelection()
    return
  }
  if (e.code === 'KeyA' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault()
    selectAll()
    return
  }
  if (e.code !== 'ArrowDown' && e.code !== 'ArrowUp') return
  e.preventDefault()
  const next = focusIndex.value + (e.code === 'ArrowDown' ? 1 : -1)
  focusIndex.value = Math.min(list.value.length - 1, Math.max(0, next))
  document.querySelectorAll<HTMLElement>('.row')[focusIndex.value]?.scrollIntoView({ block: 'nearest' })
}

/* ---------------- 多选（逻辑在 useSelection 里，搜索结果页共用同一套） ---------------- */
const listIds = computed(() => list.value.map((t) => t.id))
const selection = useSelection(listIds)
const selected = selection.selected
const selectionCount = selection.count
const clearSelection = selection.clear
const selectAll = selection.selectAll

const selectedTracks = computed(() => list.value.filter((t) => selection.has(t.id)))

function onRowClick(ev: MouseEvent, track: Track, index: number) {
  // Ctrl / Shift 是选择，其余是播放
  if (selection.onClick(track.id, index, ev)) return
  playOne(track)
}

/** 点击壳：长按刚开过菜单时吞掉这次 click */
function onRowTap(ev: MouseEvent, track: Track, index: number) {
  guardClick(() => onRowClick(ev, track, index))
}

/**
 * 长按 = 手机上的右键。
 * Android WebView / 手机浏览器长按默认选中文字，不触发 contextmenu，
 * 「下一首播放 / 加入歌单 / 下载」在触屏上只能靠这个入口。
 */
const { handlers: longPressHandlers, guardClick } = useLongPress((x, y) => {
  const el = document.elementFromPoint(x, y)?.closest('.row') as HTMLElement | null
  const idx = el?.dataset.idx ? Number(el.dataset.idx) : -1
  const track = idx >= 0 ? list.value[idx] : undefined
  if (track) emit('contextMenu', syntheticMouse(x, y), track)
})

function onCheckbox(ev: MouseEvent, track: Track, index: number) {
  selection.onCheckbox(track.id, index, ev)
}

/** 批量：全部收藏 / 取消收藏 */
const allSelectedFav = computed(
  () => selectionCount.value > 0 && selectedTracks.value.every((t) => isFav(t)),
)
function batchFav() {
  const want = !allSelectedFav.value
  for (const t of selectedTracks.value) {
    if (isFav(t) !== want) toggle(t)
  }
  useToast().push(want ? `已收藏 ${selectionCount.value} 首` : `已取消收藏 ${selectionCount.value} 首`)
}

function batchPlay() {
  const first = selectedTracks.value.find((t) => resolve.playable(t)) || selectedTracks.value[0]
  if (first) {
    player.playTrack(first, selectedTracks.value)
    clearSelection()
  }
}

function batchAdd() {
  emit('addMany', selectedTracks.value)
}

function batchRemove() {
  emit('removeMany', selectedTracks.value.map((t) => t.id))
  clearSelection()
}
</script>

<template>
  <section class="tracks" @keydown="onKey" tabindex="-1">
    <!-- 有选中就换成批量操作条，和网易云/QQ音乐一致 -->
    <div v-if="selectionCount" class="bulk">
      <span class="bulk__count">已选 {{ selectionCount }} 首</span>
      <button class="bulk__btn" @click="batchPlay"><AppIcon name="play" :size="13" />播放</button>
      <button class="bulk__btn" @click="batchFav">
        <AppIcon :name="allSelectedFav ? 'heart-fill' : 'heart'" :size="13" />
        {{ allSelectedFav ? '取消收藏' : '收藏' }}
      </button>
      <button class="bulk__btn" @click="batchAdd"><AppIcon name="plus" :size="13" />加入歌单</button>
      <button v-if="removable" class="bulk__btn bulk__btn--danger" @click="batchRemove">
        <AppIcon name="trash" :size="13" />移除
      </button>
      <span class="bulk__spacer"></span>
      <button class="bulk__btn" @click="selectAll">全选 {{ list.length }}</button>
      <button class="bulk__btn" @click="clearSelection">取消</button>
    </div>
    <div v-else-if="!hideBar" class="tracks__bar">
      <button class="btn btn--primary" :disabled="!playable.length" @click="playAll">
        <AppIcon name="play" :size="14" />播放全部
      </button>
      <span class="tracks__count">共 {{ list.length }} 首 · 可播 {{ playable.length }}</span>
      <span class="tracks__hint">按住 Ctrl / Shift 点击可多选</span>
    </div>

    <div class="list-head tracks__head">
      <span class="col-idx">#</span>
      <span class="col-name">歌曲</span>
      <span class="col-album">专辑</span>
      <span class="col-src">音源</span>
      <span class="col-time">时长</span>
    </div>

    <ul class="tracks__list">
      <li
        v-for="(track, i) in list"
        :key="track.id"
        :data-idx="i"
        class="row"
        v-on="longPressHandlers"
        :class="{
          'row--active': currentId === track.id,
          'row--pending': track.unresolved,
          'row--focus': focusIndex === i,
          'row--picked': selected.has(track.id),
        }"
        @click="onRowTap($event, track, i)"
        @contextmenu="emit('contextMenu', $event, track)"
      >
        <span class="col-idx" @click="onCheckbox($event, track, i)">
          <span v-if="resolve.isResolving(track)" class="spin" title="正在匹配音源"></span>
          <span v-else-if="currentId === track.id && player.playing.value" class="eq"><i></i><i></i><i></i></span>
          <span v-else class="col-idx__num">{{ String(i + 1).padStart(2, '0') }}</span>
          <span class="col-idx__check" :class="{ 'col-idx__check--on': selected.has(track.id) }">
            <AppIcon v-if="selected.has(track.id)" name="check" :size="10" />
          </span>
          <button class="row__play" @click.stop="playOne(track)">
            <AppIcon name="play" :size="11" />
          </button>
        </span>

        <div class="col-name">
          <img v-if="track.cover" class="row__cover" :src="coverUrl(track.cover)" alt="" loading="lazy" />
          <span v-else class="row__cover row__cover--ph"><AppIcon name="disc" :size="14" /></span>
          <div class="row__text">
            <div class="row__title">
              <span class="ellipsis">{{ track.title }}</span>
              <span v-if="track.hi_res" class="tag-hires" :title="track.quality_label">Hi-Res</span>
              <span v-else-if="track.lossless_verified" class="tag-flac" :title="track.quality_label">SQ</span>
              <span v-else-if="track.lossless" class="tag-flac tag-unverified" title="尚未通过文件头校验">SQ?</span>
              <button
                v-if="versions.countIn(track, tracks) > 1"
                class="version-badge"
                :title="`这首歌有 ${versions.countIn(track, tracks)} 个版本`"
                @click.stop="versions.showVersionPicker(track, tracks)"
              >
                {{ versions.countIn(track, tracks) }} 版本
              </button>
            </div>
            <div class="row__sub ellipsis">
              {{ track.artists }}<template v-if="track.quality_label"> · {{ track.quality_label }}</template>
              <span v-if="track.origin_title && track.origin_title !== track.title" class="row__origin">
                · 原曲 {{ track.origin_title }}
              </span>
            </div>
          </div>
        </div>

        <span class="col-album ellipsis">{{ track.album || '—' }}</span>

        <span class="col-src">
            <span v-if="resolve.isResolving(track)" class="tag-src">匹配中</span>
            <span v-else-if="track.unresolved" class="tag-src">待匹配</span>
          <span v-else class="tag-src">{{ track.matched_by || track.source_label }}</span>
        </span>

        <span class="col-time">
          <button class="row__fav" :class="{ 'row__fav--on': isFav(track) }" title="喜欢" @click.stop="toggle(track)">
            <AppIcon :name="isFav(track) ? 'heart-fill' : 'heart'" :size="14" />
          </button>
          <span class="row__dur">{{ track.duration ? fmtDuration(track.duration) : '--:--' }}</span>
        </span>
      </li>
      <li v-if="!list.length" class="empty">这里还没有内容</li>
    </ul>
  </section>
</template>

<style scoped>
.tracks { padding: 0 0 20px; outline: none; }
.tracks__bar { display: flex; align-items: center; gap: 14px; margin-bottom: 12px; }
.tracks__count { font-size: 12px; color: var(--text-4); }

.tracks__head,
.row {
  display: grid;
  grid-template-columns: 56px minmax(0, 2.2fr) minmax(0, 1.2fr) 92px 96px;
  align-items: center;
  gap: 12px;
}

.tracks__list { list-style: none; margin: 0; padding: 0; }
.row {
  height: 58px;
  border-radius: var(--radius-sm);
  cursor: default;
  transition: background 0.14s var(--ease);
}
.row:hover { background: var(--bg-hover); }
.row--active { background: var(--brand-soft); }
.row--active .row__title { color: var(--brand); }
.row--focus { box-shadow: inset 0 0 0 1px var(--brand-soft-2); }
.row--pending { opacity: 0.55; }

.col-idx {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  font-family: var(--font-num);
  font-size: 13px;
  color: var(--text-5);
}
.row__play {
  position: absolute;
  inset: 0;
  margin: auto;
  width: 24px;
  height: 24px;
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
.row:hover .col-idx > span:not(.eq):not(.col-idx__check) { visibility: hidden; }
.row:hover .eq { visibility: hidden; }
.row__play:hover { background: var(--brand-soft); }

/* 勾选框：悬停序号区时把播放按钮换成它，选中后就一直显示 */
.col-idx__check {
  position: absolute;
  inset: 0;
  margin: auto;
  width: 16px;
  height: 16px;
  display: none;
  place-items: center;
  border: 1px solid var(--line-strong);
  border-radius: 3px;
  background: var(--bg-panel);
  color: #fff;
}
.col-idx__check--on { display: grid; background: var(--brand); border-color: var(--brand); }
.col-idx:hover .row__play { opacity: 0; }
.col-idx:hover .col-idx__check { display: grid; }
/* 选中的行只显示勾选框，不要再叠一个播放按钮 */
.row--picked:hover .row__play { opacity: 0; }
.row--picked { background: var(--brand-soft); }

/* 批量操作条 */
.bulk {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 40px;
  padding: 0 14px;
  margin-bottom: 12px;
  border-radius: var(--radius-sm);
  background: var(--brand-soft);
  border: 1px solid var(--brand-soft-2);
}
.bulk__count { font-size: 12px; color: var(--brand); font-weight: 500; }
.bulk__spacer { flex: 1; }
.bulk__btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 26px;
  padding: 0 10px;
  border: 1px solid transparent;
  border-radius: 999px;
  background: transparent;
  color: var(--text-2);
  font-size: 12px;
  cursor: pointer;
  transition: background 0.14s var(--ease), color 0.14s var(--ease);
}
.bulk__btn:hover { background: var(--bg-panel); color: var(--brand); }
.bulk__btn--danger:hover { background: #fdecec; color: var(--danger); }

.tracks__hint { margin-left: auto; font-size: 11px; color: var(--text-5); }

.col-name { display: flex; align-items: center; gap: 10px; min-width: 0; }
.row__cover {
  width: 42px;
  height: 42px;
  border-radius: var(--radius-sm);
  object-fit: cover;
  flex: none;
  border: 1px solid var(--line);
}
.row__cover--ph { display: grid; place-items: center; background: var(--bg-hover); color: var(--text-5); }
.row__text { min-width: 0; }
.row__title { display: flex; align-items: center; gap: 6px; font-size: 14px; color: var(--text-1); min-width: 0; }
.row__sub { font-size: 12px; color: var(--text-4); margin-top: 3px; }
.row__origin { color: var(--text-5); }

.version-badge {
  flex: none;
  height: 16px;
  padding: 0 6px;
  border: 1px solid var(--line-strong);
  border-radius: 3px;
  background: var(--bg-panel);
  color: var(--text-3);
  font-size: 10px;
  line-height: 14px;
  cursor: pointer;
  transition: all 0.14s var(--ease);
}
.version-badge:hover { border-color: var(--brand); color: var(--brand); background: var(--brand-soft); }

.col-album { font-size: 12px; color: var(--text-4); }
.col-src { display: flex; align-items: center; gap: 6px; }
.col-time { display: flex; align-items: center; justify-content: flex-end; gap: 10px; }
.row__dur { font-family: var(--font-num); font-size: 12px; color: var(--text-4); white-space: nowrap; }
.row__fav {
  border: 0;
  background: none;
  color: var(--text-5);
  cursor: pointer;
  padding: 2px;
  opacity: 0;
  transition: opacity 0.14s var(--ease), color 0.14s var(--ease);
}
.row:hover .row__fav,
.row__fav--on { opacity: 1; }
.row__fav:hover { color: var(--brand); }
.row__fav--on { color: var(--brand); }

.eq { display: inline-flex; align-items: flex-end; gap: 2px; height: 12px; }
.eq i { display: block; width: 2px; background: var(--brand); animation: eq 0.9s ease-in-out infinite; }
.eq i:nth-child(1) { height: 40%; }
.eq i:nth-child(2) { height: 100%; animation-delay: 0.2s; }
.eq i:nth-child(3) { height: 60%; animation-delay: 0.4s; }
@keyframes eq {
  0%, 100% { transform: scaleY(0.4); }
  50% { transform: scaleY(1); }
}

/* 正在为这一首匹配：序号位置换成转圈 */
.spin {
  width: 13px;
  height: 13px;
  border: 2px solid var(--brand-soft-2);
  border-top-color: var(--brand);
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}

.empty { padding: 50px 0; text-align: center; color: var(--text-4); font-size: 13px; }
.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* ---------------------------------------------------------------- 移动端
   手机上放不下「序号 / 歌名 / 专辑 / 来源 / 时长」五列：
   只留序号 + 歌名，行高加大到 56px 方便点按。 */
@media (max-width: 768px) {
  .row {
    grid-template-columns: 30px minmax(0, 1fr) 52px;
    gap: 6px;
    height: 56px;
    padding: 0 6px;
  }
  .col-album,
  .col-src { display: none; }
  .row__title { font-size: 13px; }
  .row__sub { font-size: 11px; margin-top: 2px; }
  .row__cover { width: 40px; height: 40px; }
  .row__dur { font-size: 11px; }
  /* 触屏没有 hover：播放键只给当前这首，其余行直接点行播放 */
  .row__play { opacity: 0; }
  .row--active .row__play { opacity: 1; }
  .row__fav { opacity: 0.55; }
}
</style>
