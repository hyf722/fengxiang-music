<script setup lang="ts">
import { computed, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { coverUrl } from '../api'
import type { Track } from '../api'
import { usePlayer } from '../composables/usePlayer'
import { useFavorites } from '../composables/useFavorites'
import { useVersions } from '../composables/useVersions'
import { useSearch } from '../composables/useSearch'
import type { AudioQualityMode } from '../composables/useAudioQuality'
import { useSelection } from '../composables/useSelection'
import { useToast } from '../composables/useToast'
import { useLongPress, syntheticMouse } from '../composables/useLongPress'
import { fmtDuration } from '../utils/format'

const props = defineProps<{
  tracks: Track[]
  keyword: string
}>()

const emit = defineEmits<{
  pick: [track: Track]
  contextMenu: [ev: MouseEvent, track: Track]
  /** 批量加入歌单 */
  addMany: [tracks: Track[]]
}>()

const player = usePlayer()
const { isFav, toggle } = useFavorites()
const versions = useVersions()
const search = useSearch()
const { push } = useToast()

type Filter = 'all' | 'lossless' | 'hires' | 'by-source'
const filter = defineModel<Filter>('filter', { default: 'all' })

const losslessCount = computed(() => props.tracks.filter((t) => t.lossless).length)
const hiResCount = computed(() => props.tracks.filter((t) => t.hi_res).length)
const qualityModel = computed<AudioQualityMode>({
  get: () => search.quality.value,
  set: (v) => search.setQuality(v),
})

const grouped = computed(() => {
  const map = new Map<string, Track[]>()
  for (const t of props.tracks) {
    const key = t.matched_by || t.source_label
    if (!map.has(key)) map.set(key, [])
    map.get(key)!.push(t)
  }
  return [...map.entries()].sort((a, b) => b[1].length - a[1].length)
})

const shown = computed(() => {
  if (filter.value === 'lossless') return props.tracks.filter((t) => t.lossless)
  if (filter.value === 'hires') return props.tracks.filter((t) => t.hi_res)
  return props.tracks
})
const playingId = computed(() => (player.playing.value ? player.current.value?.id : null))

/* ---------------- 多选（和歌单列表共用同一套逻辑） ---------------- */
const shownIds = computed(() => shown.value.map((t) => t.id))
// 搜索结果是边搜边长的，不能按列表变化清空；换关键词时才清
const selection = useSelection(shownIds, false)
const selectionCount = selection.count
const selectedTracks = computed(() => props.tracks.filter((t) => selection.has(t.id)))

watch(
  () => props.keyword,
  () => selection.clear(),
)

/** 返回 true 表示这次点击用于选择，不应再触发播放 */
function onRowClick(ev: MouseEvent, track: Track, index: number): boolean {
  if (selection.onClick(track.id, index, ev)) return true
  emit('pick', track)
  return false
}

/** 点击壳：长按刚开过菜单时吞掉这次 click，别顺手把歌播了 */
function onRowTap(ev: MouseEvent, track: Track, index: number) {
  guardClick(() => onRowClick(ev, track, index))
}

/**
 * 长按 = 手机上的右键。
 * Android WebView 里长按默认是选中文字，不会触发 contextmenu，
 * 所以「下一首播放 / 加入歌单 / 下载」这些操作在手机上必须靠这里。
 */
const { handlers: longPressHandlers, guardClick } = useLongPress((x, y) => {
  const el = document.elementFromPoint(x, y)?.closest('.row') as HTMLElement | null
  const idx = el?.dataset.idx ? Number(el.dataset.idx) : -1
  const track = idx >= 0 ? shown.value[idx] : undefined
  if (track) emit('contextMenu', syntheticMouse(x, y), track)
})

const allSelectedFav = computed(
  () => selectionCount.value > 0 && selectedTracks.value.every((t) => isFav(t)),
)

function batchFav() {
  const want = !allSelectedFav.value
  for (const t of selectedTracks.value) {
    if (isFav(t) !== want) toggle(t)
  }
  push(want ? `已收藏 ${selectionCount.value} 首` : `已取消收藏 ${selectionCount.value} 首`)
}

function batchPlay() {
  const first = selectedTracks.value[0]
  if (!first) return
  player.playTrack(first, selectedTracks.value)
  selection.clear()
}

function batchAdd() {
  emit('addMany', selectedTracks.value)
}
</script>

<template>
  <div class="result">
    <div v-if="tracks.length" class="filters">
      <button class="pill" :class="{ 'pill--on': filter === 'all' }" @click="filter = 'all'">全部 {{ tracks.length }}</button>
      <button class="pill" :class="{ 'pill--on': filter === 'lossless' }" @click="filter = 'lossless'">
        <span class="tag-flac">SQ</span> 无损 {{ losslessCount }}
      </button>
      <button class="pill" :class="{ 'pill--on': filter === 'hires' }" title="只显示通过文件头校验、真实规格高于 CD 的 Hi-Res" @click="filter = 'hires'">
        <span class="tag-hires">Hi-Res</span> {{ hiResCount }}
      </button>
      <button class="pill" :class="{ 'pill--on': filter === 'by-source' }" @click="filter = 'by-source'">按音源</button>

      <label class="quality-pref" title="音质偏好，会按新偏好重新搜索">
        <span>音质</span>
        <select v-model="qualityModel" class="sort quality-select">
          <option v-for="o in search.qualityOptions" :key="o.value" :value="o.value" :title="o.hint">{{ o.label }}</option>
        </select>
      </label>

      <!-- 排序：无损顶上来 / 短的排前面 -->
      <select v-model="search.sortBy.value" class="sort" title="结果排序">
        <option value="default">默认排序</option>
        <option value="lossless">无损优先</option>
        <option value="duration">时长从短到长</option>
      </select>

      <!-- 搜索还在等慢源时可以提前收工 -->
      <button
        v-if="search.phase.value === 'searching'"
        class="pill pill--stop"
        title="不再等待剩余的慢音源"
        @click="search.cancel()"
      >
        停止等待
      </button>

      <!-- 更多音源：第三方站/聚合站慢一些，让用户自己决定要不要等 -->
      <button
        class="pill pill--more"
        :class="{ 'pill--on': search.moreSources.value }"
        :title="search.moreSources.value ? '已开启额外音源，点击关闭' : '再加 4 个第三方/聚合音源，多挖冷门歌'"
        @click="search.toggleMore()"
      >
        <AppIcon name="plus" :size="11" />
        {{ search.moreSources.value ? `已用 ${search.sourceCount.value} 个源` : '更多音源' }}
      </button>
    </div>

    <div v-if="!tracks.length" class="empty">
      <AppIcon name="search" :size="30" />
      <template v-if="search.phase.value === 'searching'">
        <p>正在搜索，稍等…</p>
      </template>
      <template v-else-if="search.degraded.value">
        <p>音源暂时没响应，这次没搜到东西。</p>
        <button class="empty__retry" @click="search.run(keyword)">重试</button>
      </template>
      <template v-else-if="search.phase.value === 'done' && search.quality.value !== 'smart'">
        <p>「{{ search.quality.value === 'hires' ? '仅 Hi-Res' : '仅无损' }}」下没有通过文件头校验的结果。</p>
        <p class="empty__hint">可以先切回「智能」再试；Hi-Res 音源本身更少见。也可在设置里换成「音质优先」。</p>
        <button class="empty__retry" @click="search.setQuality('smart')">切回智能</button>
      </template>
      <p v-else>{{ keyword ? '没有找到结果，换个关键词试试' : '输入歌名或歌手，回车开始搜索' }}</p>
    </div>

    <template v-else-if="filter === 'by-source'">
      <div class="scroll">
        <section v-for="[source, list] in grouped" :key="source" class="group">
          <div class="group__head">
            <span class="group__name">{{ source }}</span>
            <span class="group__count">{{ list.length }} 首 · {{ list.filter((t) => t.lossless).length }} 无损</span>
          </div>
          <div class="group__list">
            <button v-for="t in list" :key="t.id" class="mini" @click="emit('pick', t)">
              <img v-if="t.cover" class="mini__cover" :src="coverUrl(t.cover)" alt="" loading="lazy" />
              <span v-else class="mini__cover mini__cover--ph"><AppIcon name="disc" :size="14" /></span>
              <span class="mini__text">
                <span class="mini__title ellipsis">{{ t.title }}</span>
                <span class="mini__sub ellipsis">{{ t.artists }}</span>
              </span>
              <span v-if="t.hi_res" class="tag-hires">Hi-Res</span>
              <span v-else-if="t.lossless_verified" class="tag-flac" :title="t.quality_label">SQ</span>
              <span v-else-if="t.lossless" class="tag-flac tag-unverified" title="尚未通过文件头校验">SQ?</span>
            </button>
          </div>
        </section>
      </div>
    </template>

    <template v-else>
      <!-- 有选中就换成批量操作条 -->
      <div v-if="selectionCount" class="bulk">
        <span class="bulk__count">已选 {{ selectionCount }} 首</span>
        <button class="bulk__btn" @click="batchPlay"><AppIcon name="play" :size="13" />播放</button>
        <button class="bulk__btn" @click="batchFav">
          <AppIcon :name="allSelectedFav ? 'heart-fill' : 'heart'" :size="13" />
          {{ allSelectedFav ? '取消收藏' : '收藏' }}
        </button>
        <button class="bulk__btn" @click="batchAdd"><AppIcon name="plus" :size="13" />加入歌单</button>
        <span class="bulk__spacer"></span>
        <button class="bulk__btn" @click="selection.selectAll()">全选 {{ shown.length }}</button>
        <button class="bulk__btn" @click="selection.clear()">取消</button>
      </div>

  <div class="scroll">
    <div class="list-head head">
      <span class="c-idx">#</span>
      <span class="c-name">歌曲</span>
      <span class="c-album">专辑</span>
      <span class="c-src">音源</span>
      <span class="c-time">时长</span>
    </div>
    <div class="list">
        <div
          v-for="(t, i) in shown"
          :key="t.id"
          class="row"
          :data-idx="i"
          :class="{ 'row--playing': playingId === t.id, 'row--picked': selection.has(t.id) }"
          v-on="longPressHandlers"
          @click="onRowTap($event, t, i)"
          @contextmenu="emit('contextMenu', $event, t)"
        >
          <span class="c-idx" @click="selection.onCheckbox(t.id, i, $event)">
            <span v-if="playingId === t.id" class="eq"><i></i><i></i><i></i></span>
            <span v-else class="c-idx__num">{{ String(i + 1).padStart(2, '0') }}</span>
            <span class="c-idx__check" :class="{ 'c-idx__check--on': selection.has(t.id) }">
              <AppIcon v-if="selection.has(t.id)" name="check" :size="10" />
            </span>
            <button class="row__play"><AppIcon name="play" :size="11" /></button>
          </span>

          <span class="c-name">
            <img v-if="t.cover" class="row__cover" :src="coverUrl(t.cover)" alt="" loading="lazy" />
            <span v-else class="row__cover row__cover--ph"><AppIcon name="disc" :size="14" /></span>
            <span class="row__text">
              <span class="row__title">
                <span class="ellipsis">{{ t.title }}</span>
                <span v-if="t.hi_res" class="tag-hires" :title="t.quality_label">Hi-Res</span>
                <span v-else-if="t.lossless_verified" class="tag-flac" :title="t.quality_label">SQ</span>
                <span v-else-if="t.lossless" class="tag-flac tag-unverified" title="尚未通过文件头校验">SQ?</span>
                <button
                  v-if="versions.countIn(t, tracks) > 1"
                  class="version-badge"
                  :title="`这首歌有 ${versions.countIn(t, tracks)} 个版本`"
                  @click.stop="versions.showVersionPicker(t, tracks)"
                >
                  {{ versions.countIn(t, tracks) }} 版本
                </button>
              </span>
              <span class="row__sub ellipsis">{{ t.artists }}<template v-if="t.quality_label"> · {{ t.quality_label }}</template></span>
            </span>
          </span>

          <span class="c-album ellipsis">{{ t.album || '—' }}</span>

          <span class="c-src"><span class="tag-src">{{ t.matched_by || t.source_label }}</span></span>

          <span class="c-time">
            <button class="row__fav" :class="{ 'row__fav--on': isFav(t) }" title="喜欢" @click.stop="toggle(t)">
              <AppIcon :name="isFav(t) ? 'heart-fill' : 'heart'" :size="14" />
            </button>
            <span class="row__dur">{{ t.duration ? fmtDuration(t.duration) : '--:--' }}</span>
          </span>
        </div>
      </div>
      <p v-if="keyword" class="foot">以上是「{{ keyword }}」在 {{ grouped.length }} 个音源里的命中</p>
      </div>
    </template>
  </div>
</template>

<style scoped>
/* 搜索页：外层不滚，只有 .scroll 滚。
   这样标题、「命中多少条」和筛选条始终留在视野里。 */
.result {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
}
.scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  /* 给滚动条留位置，避免内容宽度跳动 */
  scrollbar-gutter: stable;
  margin-right: -8px;
  padding-right: 8px;
}
.filters {
  display: flex;
  flex-wrap: wrap;          /* 手机上放不下就换行，别把按钮压成竖排 */
  align-items: center;
  gap: 8px;
  margin-bottom: 14px;
}
/* 列表的表头跟着一起滚会看不见列名，钉在顶部。
   背景必须不透明，否则行内容会从表头底下透出来。 */
.list-head {
  position: sticky;
  top: 0;
  z-index: 2;
  background: var(--bg-root);
}
.pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 15px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--bg-panel);
  color: var(--text-3);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.16s var(--ease);
}
.pill:hover { border-color: var(--brand); color: var(--brand); }
.pill { flex: none; white-space: nowrap; }
.pill--on { background: var(--brand); color: var(--on-brand); border-color: var(--brand); }
.pill--on .tag-flac { color: var(--on-brand); border-color: color-mix(in srgb, var(--on-brand) 45%, transparent); }
.pill--more { margin-left: auto; }

/* 停止等待：搜索还在跑时出现，提醒用户不用死等 */
.pill--stop { border-style: dashed; color: var(--text-4); }
.pill--stop:hover { border-color: var(--danger); color: var(--danger); }

.sort {
  height: 28px;
  padding: 0 8px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--bg-panel);
  color: var(--text-3);
  font-size: 12px;
  cursor: pointer;
  outline: none;
}
.sort:hover { border-color: var(--brand); color: var(--brand); }
.quality-pref { display: inline-flex; align-items: center; gap: 5px; font-size: 11px; color: var(--text-4); }
.quality-select { color: var(--text-2); }
.tag-hires {
  display: inline-flex; align-items: center; height: 16px; padding: 0 5px;
  border: 1px solid color-mix(in srgb, #d89a38 60%, var(--line)); border-radius: 3px;
  color: #b9791a; font-size: 10px; font-weight: 600; line-height: 1; white-space: nowrap;
}
.tag-unverified { opacity: 0.55; border-style: dashed; }
.empty__hint { margin: -4px 0 0; font-size: 11px; color: var(--text-5); }

.head,
.row {
  display: grid;
  grid-template-columns: 56px minmax(0, 2.2fr) minmax(0, 1.2fr) 92px 96px;
  align-items: center;
  gap: 12px;
}

.list { display: flex; flex-direction: column; }
.row {
  height: 58px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: background 0.14s var(--ease);
}
.row:hover { background: var(--bg-hover); }
.row--playing { background: var(--brand-soft); }
.row--playing .row__title { color: var(--brand); }

.c-idx {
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
.row:hover .c-idx > span:not(.eq):not(.c-idx__check) { visibility: hidden; }
.row:hover .eq { visibility: hidden; }

/* 勾选框：悬停序号区时把播放按钮换成它，选中后常驻 */
.c-idx__check {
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
.c-idx__check--on { display: grid; background: var(--brand); border-color: var(--brand); }
.c-idx:hover .row__play { opacity: 0; }
.c-idx:hover .c-idx__check { display: grid; }
.row--picked:hover .row__play { opacity: 0; }
.row--picked { background: var(--brand-soft); }

/* 批量操作条（和歌单列表保持一致） */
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

.c-name { display: flex; align-items: center; gap: 10px; min-width: 0; }
.row__cover {
  width: 42px;
  height: 42px;
  border-radius: var(--radius-sm);
  object-fit: cover;
  flex: none;
  border: 1px solid var(--line);
}
.row__cover--ph { display: grid; place-items: center; background: var(--bg-hover); color: var(--text-5); }
.row__text { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.row__title { display: flex; align-items: center; gap: 6px; font-size: 14px; color: var(--text-1); min-width: 0; }
.row__sub { font-size: 12px; color: var(--text-4); }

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

.c-album { font-size: 12px; color: var(--text-4); }
.c-src { display: flex; align-items: center; gap: 6px; }
.c-time { display: flex; align-items: center; justify-content: flex-end; gap: 10px; }
.row__dur { font-family: var(--font-num); font-size: 12px; color: var(--text-4); }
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

.group { margin-bottom: 22px; }
.group__head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 8px; }
.group__name { font-size: 13px; color: var(--text-1); font-weight: 500; }
.group__count { font-size: 11px; color: var(--text-4); }
.group__list { display: grid; grid-template-columns: repeat(auto-fill, minmax(248px, 1fr)); gap: 10px; }
.mini {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 8px 11px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--bg-panel);
  text-align: left;
  cursor: pointer;
  min-width: 0;
  transition: border-color 0.14s var(--ease), box-shadow 0.14s var(--ease);
}
.mini:hover { border-color: var(--brand); box-shadow: var(--shadow-sm); }
.mini__cover { width: 36px; height: 36px; border-radius: var(--radius-sm); object-fit: cover; flex: none; }
.mini__cover--ph { display: grid; place-items: center; background: var(--bg-hover); color: var(--text-5); }
.mini__text { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.mini__title { font-size: 13px; color: var(--text-1); }
.mini__sub { font-size: 11px; color: var(--text-4); }

.empty { padding: 60px 0; text-align: center; color: var(--text-4); display: flex; flex-direction: column; align-items: center; gap: 10px; }

.empty__retry {
  height: 30px;
  padding: 0 18px;
  border: 1px solid var(--brand);
  border-radius: 999px;
  background: var(--brand-soft);
  color: var(--brand);
  font-size: 12px;
  cursor: pointer;
}
.empty__retry:hover { background: var(--brand); color: #fff; }
.foot { margin-top: 18px; font-size: 11px; color: var(--text-4); }
.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* ---------------------------------------------------------------- 移动端列表
   桌面是「序号 / 歌曲 / 专辑 / 音源 / 时长」五列，390px 宽下固定列就吃掉 244px，
   歌名只剩几十像素会被压没。手机上改成：
     序号 34 + 歌曲自适应 + 音源徽标 + 时长，专辑列直接不显示。
   表头也一起去掉，手机上它没有对齐意义。 */
@media (max-width: 768px) {
  .head { display: none; }
  .head,
  .row {
    grid-template-columns: 34px minmax(0, 1fr) auto auto;
    gap: 8px;
  }
  .c-album { display: none; }
  .c-src { justify-content: flex-end; }
  .c-time { gap: 6px; }
  .row { height: 56px; }
  .row__cover { width: 40px; height: 40px; }
  .row__title { font-size: 13.5px; gap: 5px; }
  .row__sub { font-size: 11.5px; }
  .row__dur { font-size: 11px; }
  .c-src .tag-src { font-size: 9.5px; padding: 0 4px; }
  .version-badge { display: none; }
}
</style>
