<script setup lang="ts">
import { onMounted, onUnmounted, shallowRef } from 'vue'
import AppIcon from './AppIcon.vue'
import { usePlayer } from '../composables/usePlayer'
import { useFavorites } from '../composables/useFavorites'
import { useToast } from '../composables/useToast'
import { api } from '../api'
import type { Track } from '../api'

export interface MenuItem {
  label: string
  icon: 'play' | 'plus' | 'heart' | 'download' | 'close' | 'trash' | 'list'
  danger?: boolean
  run: () => void
}

/**
 * 全局唯一的右键菜单：任何组件调用 open(x, y, track) 即可。
 * 菜单项按曲目即时生成，保持使用方无状态。
 */
const visible = shallowRef(false)
const x = shallowRef(0)
const y = shallowRef(0)
const items = shallowRef<MenuItem[]>([])
const track = shallowRef<Track | null>(null)

const player = usePlayer()
const { isFav, toggle } = useFavorites()
const toast = useToast()

/** 「添加到歌单」由 App 接管（它负责弹选择框） */
const emit = defineEmits<{
  addToPlaylist: [track: Track]
}>()
function onAddToPlaylist(t: Track) {
  emit('addToPlaylist', t)
}

function buildMenu(t: Track): MenuItem[] {
  const menu: MenuItem[] = [
    { label: '立即播放', icon: 'play', run: () => player.playTrack(t) },
    { label: '下一首播放', icon: 'plus', run: () => player.playNextUp(t) },
    { label: '添加到歌单', icon: 'list', run: () => onAddToPlaylist(t) },
    {
      label: isFav(t) ? '取消喜欢' : '添加到我喜欢',
      icon: 'heart',
      run: () => {
        const added = toggle(t)
        toast.push(added ? `已收藏：${t.title}` : `已取消收藏：${t.title}`)
      },
    },
    {
      label: '缓存到服务器',
      icon: 'download',
      run: async () => {
        try {
          const { job } = await api.download(t)
          toast.push(`开始缓存：${t.title}`)
          const timer = window.setInterval(async () => {
            const s = await api.downloadStatus(job)
            if (s.state === 'running') return
            window.clearInterval(timer)
            if (s.state === 'done') toast.push(`已保存：${(s.file || '').split(/[\\/]/).pop()}`)
            else toast.push(`下载失败：${s.error || ''}`, true)
          }, 900)
        } catch (err) {
          toast.push(`下载失败：${(err as Error).message}`, true)
        }
      },
    },
  ]
  return menu
}

function open(ev: MouseEvent, t: Track) {
  ev.preventDefault()
  track.value = t
  items.value = buildMenu(t)
  // 菜单宽约 180，高约 项数*36+12；贴边时翻转，避免被窗口裁掉
  const menuW = 190
  const menuH = items.value.length * 36 + 14
  x.value = Math.min(ev.clientX, window.innerWidth - menuW - 8)
  y.value = Math.min(ev.clientY, window.innerHeight - menuH - 8)
  visible.value = true
}

function close() {
  visible.value = false
}

function run(item: MenuItem) {
  item.run()
  close()
}

function onGlobalClick() {
  if (visible.value) close()
}
function onEsc(e: KeyboardEvent) {
  if (e.key === 'Escape') close()
}

onMounted(() => {
  window.addEventListener('click', onGlobalClick)
  window.addEventListener('scroll', onGlobalClick, true)
  window.addEventListener('keydown', onEsc)
})
onUnmounted(() => {
  window.removeEventListener('click', onGlobalClick)
  window.removeEventListener('scroll', onGlobalClick, true)
  window.removeEventListener('keydown', onEsc)
})

defineExpose({ open, close })
</script>

<template>
  <Teleport to="body">
    <Transition name="menu">
      <div v-if="visible" class="menu" :style="{ left: `${x}px`, top: `${y}px` }" @click.stop>
        <div class="menu__head ellipsis">{{ track?.title }}</div>
        <button
          v-for="item in items"
          :key="item.label"
          class="menu__item"
          :class="{ 'menu__item--danger': item.danger }"
          @click="run(item)"
        >
          <AppIcon :name="item.icon" :size="14" />
          <span>{{ item.label }}</span>
        </button>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.menu {
  position: fixed;
  z-index: 980;
  min-width: 186px;
  padding: 6px;
  border-radius: var(--radius);
  background: var(--bg-panel);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-lg);
}
.menu__head {
  padding: 6px 10px 8px;
  font-size: 11px;
  color: var(--text-4);
  border-bottom: 1px solid var(--line-soft);
  margin-bottom: 4px;
}
.menu__item {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  height: 34px;
  padding: 0 10px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--text-2);
  font-size: 13px;
  cursor: pointer;
  text-align: left;
  transition: background 0.14s var(--ease), color 0.14s var(--ease);
}
.menu__item:hover { background: var(--brand-soft); color: var(--brand); }
.menu__item--danger:hover { background: #fdecec; color: var(--danger); }

.ellipsis { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.menu-enter-active,
.menu-leave-active { transition: opacity 0.12s var(--ease), transform 0.12s var(--ease); }
.menu-enter-from,
.menu-leave-to { opacity: 0; transform: scale(0.96); }
</style>
