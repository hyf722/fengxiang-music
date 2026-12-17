<script setup lang="ts">
import { computed, onMounted, shallowRef } from 'vue'
import AppIcon from './AppIcon.vue'
import { api } from '../api'
import type { Track } from '../api'
import { usePlayer } from '../composables/usePlayer'
import { useToast } from '../composables/useToast'

const { push } = useToast()
const player = usePlayer()

interface Item {
  name: string
  title: string
  size: number
  size_text: string
  mtime: number
  ext: string
}

const dir = shallowRef('')
const items = shallowRef<Item[]>([])
const totalText = shallowRef('')
const loading = shallowRef(true)

async function load() {
  loading.value = true
  try {
    const data = await api.downloads()
    dir.value = data.dir
    items.value = data.items || []
    totalText.value = data.total_text
  } catch (err) {
    push(`读取下载目录失败：${(err as Error).message}`, true)
  } finally {
    loading.value = false
  }
}

onMounted(load)

/** 本地文件当成一首歌塞进播放器 */
function toTrack(it: Item): Track {
  const [title, artists] = it.title.split(/\s+-\s+/, 2)
  return {
    id: `local_${it.name}`,
    title: title || it.title,
    artists: artists || '',
    album: '本地文件',
    source: 'LocalFile',
    source_label: '本地',
    ext: it.ext,
    // 本地文件是不是无损，看后缀就够了
    lossless: ['flac', 'ape', 'wav', 'alac'].includes(it.ext),
    size: it.size_text,
    duration: 0,
    duration_text: '',
    cover: '',
    lrc: [],
    url: api.downloadUrl(it.name),
    headers: {},
    protocol: 'HTTP',
  }
}

function playOne(it: Item) {
  player.playTrack(toTrack(it), items.value.map(toTrack))
}

function playAll() {
  if (!items.value.length) return
  player.playTrack(toTrack(items.value[0]), items.value.map(toTrack))
}

async function remove(it: Item) {
  try {
    await api.deleteDownload(it.name)
    push(`已删除：${it.title}`)
    await load()
  } catch (err) {
    push(`删除失败：${(err as Error).message}`, true)
  }
}

const fmtDate = (ts: number) =>
  new Date(ts * 1000).toLocaleDateString('zh-CN', { month: '2-digit', day: '2-digit' })

const isEmpty = computed(() => !loading.value && items.value.length === 0)
</script>

<template>
  <div class="downloads">
    <div class="bar">
      <button class="btn btn--primary" :disabled="!items.length" @click="playAll">
        <AppIcon name="play" :size="14" />播放全部
      </button>
      <button class="btn" @click="load"><AppIcon name="refresh" :size="14" />刷新</button>
      <span class="bar__info">
        {{ items.length }} 个文件 · {{ totalText }}
      </span>
    </div>

    <p class="note">
      这些文件存在<b>服务器</b>上，不占你的设备空间；换手机、换浏览器登录同一个账号都能听。
    </p>

    <div v-if="loading" class="empty">读取中…</div>
    <div v-else-if="isEmpty" class="empty">
      <AppIcon name="download" :size="30" />
      <p>还没有缓存过歌曲。在任意歌曲上右键 →「缓存到服务器」即可。</p>
    </div>

    <ul v-else class="list">
      <li v-for="it in items" :key="it.name" class="row" @dblclick="playOne(it)">
        <button class="row__play" @click.stop="playOne(it)">
          <AppIcon name="play" :size="12" />
        </button>

        <span class="row__main">
          <span class="row__title ellipsis">{{ it.title }}</span>
          <span class="row__sub">
            <span class="tag-ext">{{ it.ext.toUpperCase() }}</span>
            {{ it.size_text }} · {{ fmtDate(it.mtime) }}
          </span>
        </span>

        <a class="row__act" :href="api.downloadUrl(it.name, true)" :download="it.name" title="另存为">
          <AppIcon name="download" :size="15" />
        </a>
        <button class="row__act row__act--danger" title="删除" @click.stop="remove(it)">
          <AppIcon name="trash" :size="15" />
        </button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.note {
  margin: 10px 0 14px;
  font-size: 11.5px;
  line-height: 1.7;
  color: var(--text-4);
}
.note b { color: var(--text-3); font-weight: 500; }

.bar { display: flex; align-items: center; gap: 10px; margin-bottom: 16px; }
.bar__info { font-size: 11px; color: var(--text-4); }
.bar__info em { font-style: normal; color: var(--text-5); }

.empty {
  padding: 60px 0;
  text-align: center;
  color: var(--text-4);
  font-size: 13px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}

.list { list-style: none; margin: 0; padding: 0; }
.row {
  display: flex;
  align-items: center;
  gap: 12px;
  height: 58px;
  padding: 0 12px;
  border-radius: var(--radius-sm);
  transition: background 0.14s var(--ease);
}
.row:hover { background: var(--bg-hover); }

.row__play {
  width: 26px;
  height: 26px;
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
.row__play:hover { background: var(--brand-soft); }

.row__main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.row__title { font-size: 14px; color: var(--text-1); }
.row__sub { font-size: 12px; color: var(--text-4); display: flex; align-items: center; gap: 8px; }

.tag-ext {
  font-size: 9px;
  font-style: italic;
  font-weight: 700;
  border: 1px solid var(--flac);
  border-radius: 2px;
  color: var(--flac);
  padding: 0 3px;
  line-height: 13px;
}

.row__act {
  flex: none;
  border: 0;
  background: none;
  color: var(--text-5);
  cursor: pointer;
  padding: 4px;
  display: grid;
  place-items: center;
  transition: color 0.14s var(--ease);
}
.row__act:hover { color: var(--brand); }
.row__act--danger:hover { color: var(--danger); }

.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
